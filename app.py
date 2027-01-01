import calendar
import math
import os
import re
import sqlite3
from datetime import date, datetime, timedelta
from functools import wraps

from flask import Flask, abort, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import (
    CATEGORIES,
    get_db,
    get_expenses_dashboard_data,
    get_user_by_id,
    init_db,
    seed_db,
)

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
    if _parse_iso_date(date_str) is None:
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


def _render_profile(user, **context):
    """Render the profile template with non-sensitive user metadata."""
    public_user = {
        "id": user["id"],
        "name": user["name"],
        "email": user["email"],
    }
    return render_template(
        "profile.html",
        user=public_user,
        initials=_build_initials(user["name"]),
        member_since=_format_member_since(user["created_at"]),
        **context,
    )


def _parse_iso_date(raw_value):
    """Validate a YYYY-MM-DD string and return a date object, or None if invalid."""
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_value):
        return None
    try:
        return datetime.strptime(raw_value, "%Y-%m-%d").date()
    except ValueError:
        return None


def _extract_and_validate_date_filter(args):
    """Parse and validate optional start_date and end_date query parameters."""
    start_raw = (args.get("start_date") or "").strip()
    end_raw = (args.get("end_date") or "").strip()
    inputs = {"start_date": start_raw, "end_date": end_raw}

    if not start_raw and not end_raw:
        return {
            "start_date": None,
            "end_date": None,
            "inputs": inputs,
            "error": None,
            "is_active": False,
        }

    start_dt = _parse_iso_date(start_raw) if start_raw else None
    end_dt = _parse_iso_date(end_raw) if end_raw else None

    if (start_raw and start_dt is None) or (end_raw and end_dt is None):
        return {
            "start_date": None,
            "end_date": None,
            "inputs": inputs,
            "error": "Please enter valid dates in YYYY-MM-DD format.",
            "is_active": False,
        }

    if start_dt and end_dt and start_dt > end_dt:
        return {
            "start_date": None,
            "end_date": None,
            "inputs": inputs,
            "error": "Start date cannot be after end date.",
            "is_active": False,
        }

    return {
        "start_date": start_raw or None,
        "end_date": end_raw or None,
        "inputs": inputs,
        "error": None,
        "is_active": True,
    }


def _build_date_presets(today, active_start, active_end, has_error=False):
    """Build quick date-range presets relative to today with active state."""
    month_start = today.replace(day=1)
    month_last_day = calendar.monthrange(today.year, today.month)[1]
    month_end = today.replace(day=month_last_day)

    prev_month_end = month_start - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)
    last_7_start = today - timedelta(days=6)

    presets = [
        {"key": "all", "label": "All time", "start_date": "", "end_date": ""},
        {
            "key": "this_month",
            "label": "This month",
            "start_date": month_start.isoformat(),
            "end_date": month_end.isoformat(),
        },
        {
            "key": "last_month",
            "label": "Last month",
            "start_date": prev_month_start.isoformat(),
            "end_date": prev_month_end.isoformat(),
        },
        {
            "key": "last_7_days",
            "label": "Last 7 days",
            "start_date": last_7_start.isoformat(),
            "end_date": today.isoformat(),
        },
    ]

    curr_start = active_start or ""
    curr_end = active_end or ""
    for preset in presets:
        preset["active"] = (
            not has_error
            and curr_start == preset["start_date"]
            and curr_end == preset["end_date"]
        )
    return presets


def _get_expenses_dashboard(conn, user_id, start_date=None, end_date=None):
    """Fetch filtered expense rows, summary metrics, and category breakdown."""
    month_prefix = date.today().strftime("%Y-%m")
    rows, summary, category_rows = get_expenses_dashboard_data(
        conn,
        user_id,
        month_prefix,
        start_date=start_date,
        end_date=end_date,
    )
    category_breakdown = _build_category_breakdown(category_rows, summary["total_spent"])
    return rows, summary, category_breakdown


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
        user = get_user_by_id(conn, user_id)
        if user is None:
            session.clear()
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login"))

        if request.method == "GET":
            return _render_profile(user)

        action = (request.form.get("action") or "").strip()
        if action == "update_name":
            name = (request.form.get("name") or "").strip()
            if not name:
                return _render_profile(
                    user,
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
    date_filter = _extract_and_validate_date_filter(request.args)

    conn = get_db()
    try:
        if not _user_exists(conn, user_id):
            session.clear()
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login"))

        rows, summary, category_breakdown = _get_expenses_dashboard(
            conn,
            user_id,
            start_date=date_filter["start_date"],
            end_date=date_filter["end_date"],
        )
    finally:
        conn.close()

    presets = _build_date_presets(
        date.today(),
        date_filter["start_date"],
        date_filter["end_date"],
        has_error=bool(date_filter["error"]),
    )

    return render_template(
        "expenses.html",
        expenses=rows,
        total_count=summary["total_count"],
        total_spent_formatted=_format_inr(summary["total_spent"]),
        month_spent_formatted=_format_inr(summary["month_spent"]),
        category_breakdown=category_breakdown,
        filter_inputs=date_filter["inputs"],
        filter_error=date_filter["error"],
        has_active_filter=date_filter["is_active"],
        presets=presets,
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
