import math
import os
import re
import sqlite3
from datetime import date, datetime
from functools import wraps

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import CATEGORIES, get_db, init_db, seed_db

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-secret-change-in-production")

EMAIL_PATTERN = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def login_required(view):
    """Redirect unauthenticated requests to the sign-in page."""
    @wraps(view)
    def wrapped_view(*args, **kwargs):
        if "user_id" not in session:
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped_view


def _validate_registration(name, email, password):
    """Validate registration fields and return an error message if invalid."""
    if not name:
        return "Full name is required."
    if not email:
        return "Email address is required."
    if not EMAIL_PATTERN.match(email):
        return "Please enter a valid email address."
    if len(password) < 8:
        return "Password must be at least 8 characters long."
    return None


def _build_initials(name):
    """Return up to two uppercase initials derived from a user's display name."""
    parts = [part for part in (name or "").split() if part]
    if not parts:
        return "U"
    return "".join(part[0].upper() for part in parts[:2])


def _format_member_since(created_at):
    """Format an SQLite timestamp string as a readable membership date."""
    if not created_at:
        return "Recently"
    try:
        parsed = datetime.strptime(created_at, "%Y-%m-%d %H:%M:%S")
        return parsed.strftime("%d %b %Y")
    except ValueError:
        return created_at[:10]


@app.template_filter("inr")
def _format_inr(amount):
    """Format a numeric amount in Indian Rupees."""
    return f"₹{float(amount or 0.0):,.2f}"


def _extract_expense_form(form):
    """Extract raw expense form fields for validation and re-rendering."""
    return {
        "amount": (form.get("amount") or "").strip(),
        "category": (form.get("category") or "").strip(),
        "date": (form.get("date") or "").strip(),
        "description": (form.get("description") or "").strip(),
    }


def _validate_expense(form_data):
    """Validate expense form inputs and return (cleaned_data, error_message)."""
    amount_raw = form_data["amount"]
    try:
        parsed_amount = float(amount_raw)
    except ValueError:
        return None, "Please enter a valid positive amount."

    rounded_amount = round(parsed_amount, 2)
    if not math.isfinite(parsed_amount) or rounded_amount <= 0:
        return None, "Please enter a valid positive amount."

    category = form_data["category"]
    if category not in CATEGORIES:
        return None, "Please select a valid category."

    date_str = form_data["date"]
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", date_str):
        return None, "Please enter a valid date (YYYY-MM-DD)."
    try:
        datetime.strptime(date_str, "%Y-%m-%d")
    except ValueError:
        return None, "Please enter a valid date (YYYY-MM-DD)."

    description = form_data["description"]
    if len(description) > 200:
        return None, "Description must be 200 characters or fewer."

    return {
        "amount": rounded_amount,
        "category": category,
        "date": date_str,
        "description": description or None,
    }, None


def _get_owned_expense(conn, expense_id, user_id):
    """Return an expense row owned by user_id or abort with 404."""
    expense = conn.execute(
        """
        SELECT id, user_id, amount, category, date, description
        FROM expenses
        WHERE id = ? AND user_id = ?
        """,
        (expense_id, user_id),
    ).fetchone()
    if expense is None:
        abort(404)
    return expense


def _user_exists(conn, user_id):
    """Verify that the session user still exists in the database."""
    return conn.execute("SELECT 1 FROM users WHERE id = ?", (user_id,)).fetchone() is not None


def _build_category_breakdown(category_rows, total_spent):
    """Build sorted category summary entries with formatted totals and share."""
    total_value = float(total_spent or 0.0)
    breakdown = []
    for row in category_rows:
        category_total = float(row["category_total"] or 0.0)
        share_pct = round((category_total / total_value) * 100, 1) if total_value > 0 else 0.0
        breakdown.append(
            {
                "category": row["category"],
                "expense_count": row["expense_count"],
                "total": category_total,
                "total_formatted": _format_inr(category_total),
                "share_pct": share_pct,
            }
        )
    return breakdown


def _get_user_profile_and_summary(conn, user_id):
    """Fetch user metadata, aggregate metrics, and category breakdown for user_id."""
    user = conn.execute(
        "SELECT id, name, email, password_hash, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None:
        return None, None, []

    month_prefix = date.today().strftime("%Y-%m")
    summary = conn.execute(
        """
        SELECT
            COUNT(*) AS total_count,
            COALESCE(SUM(amount), 0.0) AS total_spent,
            COALESCE(SUM(CASE WHEN substr(date, 1, 7) = ? THEN amount ELSE 0.0 END), 0.0) AS month_spent
        FROM expenses
        WHERE user_id = ?
        """,
        (month_prefix, user_id),
    ).fetchone()
    category_rows = conn.execute(
        """
        SELECT
            category,
            COUNT(*) AS expense_count,
            COALESCE(SUM(amount), 0.0) AS category_total
        FROM expenses
        WHERE user_id = ?
        GROUP BY category
        ORDER BY category_total DESC, category ASC
        """,
        (user_id,),
    ).fetchall()
    category_breakdown = _build_category_breakdown(category_rows, summary["total_spent"])
    return user, summary, category_breakdown


def _render_profile(user, summary, category_breakdown, **context):
    """Render the profile template with formatted user, summary, and category metrics."""
    return render_template(
        "profile.html",
        user=user,
        summary=summary,
        category_breakdown=category_breakdown,
        initials=_build_initials(user["name"]),
        member_since=_format_member_since(user["created_at"]),
        total_spent_formatted=_format_inr(summary["total_spent"]),
        month_spent_formatted=_format_inr(summary["month_spent"]),
        **context,
    )


def _validate_password_change(stored_hash, current_password, new_password, confirm_password):
    """Validate password change inputs and return an error message if invalid."""
    if not current_password or not new_password or not confirm_password:
        return "All password fields are required."
    if not check_password_hash(stored_hash, current_password):
        return "Current password is incorrect."
    if len(new_password) < 8:
        return "New password must be at least 8 characters long."
    if new_password != confirm_password:
        return "New passwords do not match."
    return None


with app.app_context():
    init_db()
    seed_db()


# ------------------------------------------------------------------ #
# Routes                                                              #
# ------------------------------------------------------------------ #

@app.route("/")
def landing():
    return render_template("landing.html")


@app.route("/register", methods=["GET", "POST"])
def register():
    if "user_id" in session:
        return redirect(url_for("landing"))

    if request.method == "GET":
        return render_template("register.html")

    name = (request.form.get("name") or "").strip()
    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    error = _validate_registration(name, email, password)
    if error:
        return render_template("register.html", error=error, name=name, email=email)

    conn = get_db()
    try:
        existing_user = conn.execute(
            "SELECT id FROM users WHERE email = ?",
            (email,),
        ).fetchone()
        if existing_user is not None:
            return render_template(
                "register.html",
                error="An account with this email already exists.",
                name=name,
                email=email,
            )

        password_hash = generate_password_hash(password)
        try:
            conn.execute(
                "INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)",
                (name, email, password_hash),
            )
            conn.commit()
        except sqlite3.IntegrityError:
            conn.rollback()
            return render_template(
                "register.html",
                error="An account with this email already exists.",
                name=name,
                email=email,
            )
    finally:
        conn.close()

    flash("Account created successfully. Please sign in.", "success")
    return redirect(url_for("login"))


@app.route("/login", methods=["GET", "POST"])
def login():
    if "user_id" in session:
        return redirect(url_for("landing"))

    if request.method == "GET":
        return render_template("login.html")

    email = (request.form.get("email") or "").strip().lower()
    password = request.form.get("password") or ""

    if not email or not password:
        return render_template(
            "login.html",
            error="Email address and password are required.",
            email=email,
        )

    conn = get_db()
    try:
        user = conn.execute(
            "SELECT id, name, email, password_hash FROM users WHERE email = ?",
            (email,),
        ).fetchone()
    finally:
        conn.close()

    if user is None or not check_password_hash(user["password_hash"], password):
        return render_template(
            "login.html",
            error="Invalid email or password.",
            email=email,
        )

    session.clear()
    session["user_id"] = user["id"]
    session["user_name"] = user["name"]
    return redirect(url_for("landing"))


@app.route("/logout")
def logout():
    session.clear()
    flash("You have been signed out.", "success")
    return redirect(url_for("login"))


@app.route("/terms")
def terms():
    return render_template("terms.html")


@app.route("/privacy")
def privacy():
    return render_template("privacy.html")


@app.route("/profile", methods=["GET", "POST"])
@login_required
def profile():
    user_id = session["user_id"]
    conn = get_db()
    try:
        user, summary, category_breakdown = _get_user_profile_and_summary(conn, user_id)
        if user is None:
            session.clear()
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login"))

        if request.method == "GET":
            return _render_profile(user, summary, category_breakdown)

        action = (request.form.get("action") or "").strip()
        if action == "update_name":
            name = (request.form.get("name") or "").strip()
            if not name:
                return _render_profile(
                    user,
                    summary,
                    category_breakdown,
                    profile_error="Full name is required.",
                    name_input=name,
                )

            conn.execute(
                "UPDATE users SET name = ? WHERE id = ?",
                (name, user_id),
            )
            conn.commit()
            session["user_name"] = name
            flash("Profile name updated.", "success")
            return redirect(url_for("profile"))

        if action == "change_password":
            current_password = request.form.get("current_password") or ""
            new_password = request.form.get("new_password") or ""
            confirm_password = request.form.get("confirm_password") or ""

            password_error = _validate_password_change(
                user["password_hash"],
                current_password,
                new_password,
                confirm_password,
            )
            if password_error:
                return _render_profile(
                    user,
                    summary,
                    category_breakdown,
                    password_error=password_error,
                )

            new_hash = generate_password_hash(new_password)
            conn.execute(
                "UPDATE users SET password_hash = ? WHERE id = ?",
                (new_hash, user_id),
            )
            conn.commit()
            flash("Password updated successfully.", "success")
            return redirect(url_for("profile"))

        return _render_profile(
            user,
            summary,
            category_breakdown,
            profile_error="Invalid profile action.",
        )
    finally:
        conn.close()


# ------------------------------------------------------------------ #
# Expense routes                                                      #
# ------------------------------------------------------------------ #


@app.route("/expenses")
@login_required
def expenses():
    user_id = session["user_id"]
    conn = get_db()
    try:
        if not _user_exists(conn, user_id):
            session.clear()
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login"))

        rows = conn.execute(
            """
            SELECT id, amount, category, date, description
            FROM expenses
            WHERE user_id = ?
            ORDER BY date DESC, id DESC
            """,
            (user_id,),
        ).fetchall()
    finally:
        conn.close()

    total_spent = sum(row["amount"] for row in rows)
    return render_template(
        "expenses.html",
        expenses=rows,
        total_count=len(rows),
        total_spent_formatted=_format_inr(total_spent),
    )


@app.route("/expenses/add", methods=["GET", "POST"])
@login_required
def add_expense():
    user_id = session["user_id"]
    if request.method == "GET":
        return render_template(
            "expense_form.html",
            mode="add",
            categories=CATEGORIES,
            form_data={
                "amount": "",
                "category": CATEGORIES[0],
                "date": date.today().isoformat(),
                "description": "",
            },
        )

    form_data = _extract_expense_form(request.form)
    cleaned, error = _validate_expense(form_data)
    if error:
        return render_template(
            "expense_form.html",
            mode="add",
            categories=CATEGORIES,
            form_data=form_data,
            error=error,
        )

    conn = get_db()
    try:
        if not _user_exists(conn, user_id):
            session.clear()
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login"))

        conn.execute(
            """
            INSERT INTO expenses (user_id, amount, category, date, description)
            VALUES (?, ?, ?, ?, ?)
            """,
            (
                user_id,
                cleaned["amount"],
                cleaned["category"],
                cleaned["date"],
                cleaned["description"],
            ),
        )
        conn.commit()
    finally:
        conn.close()

    flash("Expense added.", "success")
    return redirect(url_for("expenses"))


@app.route("/expenses/<int:id>/edit", methods=["GET", "POST"])
@login_required
def edit_expense(id):
    user_id = session["user_id"]
    conn = get_db()
    try:
        expense = _get_owned_expense(conn, id, user_id)

        if request.method == "GET":
            return render_template(
                "expense_form.html",
                mode="edit",
                expense=expense,
                categories=CATEGORIES,
                form_data={
                    "amount": f"{expense['amount']:.2f}",
                    "category": expense["category"],
                    "date": expense["date"],
                    "description": expense["description"] or "",
                },
            )

        form_data = _extract_expense_form(request.form)
        cleaned, error = _validate_expense(form_data)
        if error:
            return render_template(
                "expense_form.html",
                mode="edit",
                expense=expense,
                categories=CATEGORIES,
                form_data=form_data,
                error=error,
            )

        conn.execute(
            """
            UPDATE expenses
            SET amount = ?, category = ?, date = ?, description = ?
            WHERE id = ? AND user_id = ?
            """,
            (
                cleaned["amount"],
                cleaned["category"],
                cleaned["date"],
                cleaned["description"],
                id,
                user_id,
            ),
        )
        conn.commit()
    finally:
        conn.close()

    flash("Expense updated.", "success")
    return redirect(url_for("expenses"))


@app.route("/expenses/<int:id>/delete", methods=["POST"])
@login_required
def delete_expense(id):
    user_id = session["user_id"]
    conn = get_db()
    try:
        cursor = conn.execute(
            "DELETE FROM expenses WHERE id = ? AND user_id = ?",
            (id, user_id),
        )
        if cursor.rowcount == 0:
            abort(404)
        conn.commit()
    finally:
        conn.close()

    flash("Expense deleted.", "success")
    return redirect(url_for("expenses"))


if __name__ == "__main__":
    app.run(debug=True, port=5001)
