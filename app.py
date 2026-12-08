import os
import re
import sqlite3
from datetime import date, datetime
from functools import wraps

from flask import Flask, flash, redirect, render_template, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from database.db import get_db, init_db, seed_db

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


def _format_inr(amount):
    """Format a numeric amount in Indian Rupees."""
    return f"₹{float(amount or 0.0):,.2f}"


def _get_user_profile_and_summary(conn, user_id):
    """Fetch user account metadata and aggregate expense metrics for user_id."""
    user = conn.execute(
        "SELECT id, name, email, password_hash, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()
    if user is None:
        return None, None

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
    return user, summary


def _render_profile(user, summary, **context):
    """Render the profile template with formatted user and summary metrics."""
    return render_template(
        "profile.html",
        user=user,
        summary=summary,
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
        user, summary = _get_user_profile_and_summary(conn, user_id)
        if user is None:
            session.clear()
            flash("Please sign in to continue.", "error")
            return redirect(url_for("login"))

        if request.method == "GET":
            return _render_profile(user, summary)

        action = (request.form.get("action") or "").strip()
        if action == "update_name":
            name = (request.form.get("name") or "").strip()
            if not name:
                return _render_profile(
                    user,
                    summary,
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
            profile_error="Invalid profile action.",
        )
    finally:
        conn.close()


# ------------------------------------------------------------------ #
# Placeholder routes — students will implement these                  #
# ------------------------------------------------------------------ #


@app.route("/expenses/add")
def add_expense():
    return "Add expense — coming in Step 7"


@app.route("/expenses/<int:id>/edit")
def edit_expense(id):
    return "Edit expense — coming in Step 8"


@app.route("/expenses/<int:id>/delete")
def delete_expense(id):
    return "Delete expense — coming in Step 9"


if __name__ == "__main__":
    app.run(debug=True, port=5001)
