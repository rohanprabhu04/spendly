from datetime import date
import os
import sqlite3

from werkzeug.security import generate_password_hash

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "expense_tracker.db")

CATEGORIES = (
    "Food",
    "Transport",
    "Bills",
    "Health",
    "Entertainment",
    "Shopping",
    "Other",
)


def get_db():
    """Open and return a SQLite connection with Row access and foreign keys enabled."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db():
    """Create database tables if they do not already exist."""
    conn = get_db()
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                name TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL,
                password_hash TEXT NOT NULL,
                created_at TEXT DEFAULT (datetime('now'))
            )
            """
        )
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS expenses (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                amount REAL NOT NULL,
                category TEXT NOT NULL,
                date TEXT NOT NULL,
                description TEXT,
                created_at TEXT DEFAULT (datetime('now')),
                FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE
            )
            """
        )
        conn.commit()
    finally:
        conn.close()


def seed_db():
    """Insert demo user and 8 sample expenses once if the users table is empty."""
    conn = get_db()
    try:
        existing_user = conn.execute("SELECT 1 FROM users LIMIT 1").fetchone()
        if existing_user is not None:
            return

        password_hash = generate_password_hash("demo123")
        cursor = conn.execute(
            """
            INSERT INTO users (name, email, password_hash)
            VALUES (?, ?, ?)
            """,
            ("Demo User", "demo@spendly.com", password_hash),
        )
        user_id = cursor.lastrowid

        today = date.today()
        sample_expenses = [
            (user_id, 245.50, "Food", today.replace(day=1).isoformat(), "Morning coffee and breakfast"),
            (user_id, 120.00, "Transport", today.replace(day=4).isoformat(), "Metro card recharge"),
            (user_id, 1499.00, "Bills", today.replace(day=7).isoformat(), "Monthly broadband bill"),
            (user_id, 650.00, "Health", today.replace(day=10).isoformat(), "Pharmacy vitamins and checkup"),
            (user_id, 499.00, "Entertainment", today.replace(day=14).isoformat(), "Movie tickets and snacks"),
            (user_id, 1250.75, "Shopping", today.replace(day=18).isoformat(), "Running shoes"),
            (user_id, 320.00, "Other", today.replace(day=22).isoformat(), "Stationery and notebook"),
            (user_id, 185.00, "Food", today.replace(day=26).isoformat(), "Dinner takeout"),
        ]

        conn.executemany(
            """
            INSERT INTO expenses (user_id, amount, category, date, description)
            VALUES (?, ?, ?, ?, ?)
            """,
            sample_expenses,
        )
        conn.commit()
    finally:
        conn.close()


def get_user_by_id(conn, user_id):
    """Fetch user account metadata (including password_hash for verification) by id."""
    return conn.execute(
        "SELECT id, name, email, password_hash, created_at FROM users WHERE id = ?",
        (user_id,),
    ).fetchone()


def get_expenses_dashboard_data(conn, user_id, month_prefix, start_date=None, end_date=None):
    """Query filtered expense rows, summary aggregates, and category totals using static SQL."""
    filter_params = (user_id, start_date, start_date, end_date, end_date)
    rows = conn.execute(
        """
        SELECT id, amount, category, date, description
        FROM expenses
        WHERE user_id = ?
          AND (? IS NULL OR date >= ?)
          AND (? IS NULL OR date <= ?)
        ORDER BY date DESC, id DESC
        """,
        filter_params,
    ).fetchall()

    summary = conn.execute(
        """
        SELECT
            COUNT(*) AS total_count,
            COALESCE(SUM(amount), 0.0) AS total_spent,
            COALESCE(SUM(CASE WHEN substr(date, 1, 7) = ? THEN amount ELSE 0.0 END), 0.0) AS month_spent
        FROM expenses
        WHERE user_id = ?
          AND (? IS NULL OR date >= ?)
          AND (? IS NULL OR date <= ?)
        """,
        (month_prefix, *filter_params),
    ).fetchone()

    category_rows = conn.execute(
        """
        SELECT
            category,
            COUNT(*) AS expense_count,
            COALESCE(SUM(amount), 0.0) AS category_total
        FROM expenses
        WHERE user_id = ?
          AND (? IS NULL OR date >= ?)
          AND (? IS NULL OR date <= ?)
        GROUP BY category
        ORDER BY category_total DESC, category ASC
        """,
        filter_params,
    ).fetchall()

    return rows, summary, category_rows
