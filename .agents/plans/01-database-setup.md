# Implementation Plan: Step 1 — Database Setup

## Goal Description

Replace the stub in `database/db.py` with a working SQLite data layer using Python's standard library `sqlite3` and `werkzeug.security`, and wire database initialization and seeding into `app.py` on startup. This establishes the persistent data foundation (`users` and `expenses` tables, foreign key enforcement with `ON DELETE CASCADE`, and demo seed data) required by all upcoming authentication, profile, and expense-tracking steps.

---

## User Review Required

> [!IMPORTANT]
> **Database filename (`expense_tracker.db`)**: Section 5.A of `.gemini/specs/01-database-setup.md` allows `spendly.db` or `expense_tracker.db`. This plan uses **`expense_tracker.db`** in the project root because `.gitignore` and `GEMINI.md` already specify `expense_tracker.db`.

> [!NOTE]
> **Module-level startup initialization in `app.py`**: Calling `with app.app_context(): init_db(); seed_db()` at module scope (after `app = Flask(__name__)`) ensures the database is initialized regardless of whether the app is launched via `python app.py`, `flask run`, or imported by a WSGI server / test client. Both functions are idempotent, so Flask's `debug=True` reloader executing the module twice is safe.

> [!NOTE]
> **No new files created**: Per Section 8 (`Files to Create: None`) and your confirmation, no separate test file is created; verification uses inline Python commands.

---

## Proposed Changes

### Data Model Overview

```mermaid
erDiagram
    users ||--o{ expenses : "has many (ON DELETE CASCADE)"
    users {
        INTEGER id PK "AUTOINCREMENT"
        TEXT name "NOT NULL"
        TEXT email "UNIQUE NOT NULL"
        TEXT password_hash "NOT NULL"
        TEXT created_at "DEFAULT (datetime('now'))"
    }
    expenses {
        INTEGER id PK "AUTOINCREMENT"
        INTEGER user_id FK "NOT NULL -> users.id"
        REAL amount "NOT NULL"
        TEXT category "NOT NULL"
        TEXT date "NOT NULL (YYYY-MM-DD)"
        TEXT description "Nullable"
        TEXT created_at "DEFAULT (datetime('now'))"
    }
```

---

### Database Layer

Implement connection handling, schema creation, and idempotent demo data seeding in `database/db.py` using raw parameterized SQL (`sqlite3`) and `werkzeug.security.generate_password_hash`.

#### [MODIFY] [db.py](file:///D:/programming/campusx/claude%20code%20tutorial/expense-tracker/database/db.py)

Key design details:
- **`DB_PATH`**: `os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "expense_tracker.db")` — always resolves to the project root regardless of current working directory.
- **`CATEGORIES`**: Fixed tuple `("Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other")` matching Section 10 of the spec.
- **`get_db()`**:
  - Opens a connection to `DB_PATH` via `sqlite3.connect(DB_PATH)`.
  - Sets `conn.row_factory = sqlite3.Row` for dictionary-like column access.
  - Executes `conn.execute("PRAGMA foreign_keys = ON")` on every connection.
  - Returns `conn`.
- **`init_db()`**:
  - Opens a connection via `get_db()`, creates `users` and `expenses` with `CREATE TABLE IF NOT EXISTS`, commits, and closes the connection in a `try...finally` block.
  - Uses `DEFAULT (datetime('now'))` (parentheses required by SQLite DDL for function defaults).
  - Configures `FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE` on `expenses`.
- **`seed_db()`**:
  - Opens a connection via `get_db()` and checks `SELECT 1 FROM users LIMIT 1`. If a row exists, closes the connection and returns early to prevent duplicates.
  - Inserts one demo user (`Demo User`, `demo@spendly.com`, `generate_password_hash("demo123")`) using parameterized SQL (`?` placeholders) and captures `cursor.lastrowid` as `user_id`.
  - Inserts **8 sample expenses** via `executemany` with parameterized SQL:
    - All linked to `user_id`.
    - Covers all 7 categories at least once (`Food` x2, `Transport`, `Bills`, `Health`, `Entertainment`, `Shopping`, `Other`).
    - Uses `float` values for `amount` (e.g., `245.50`, `120.00`, `1499.00`, `650.00`, `499.00`, `1250.75`, `320.00`, `185.00`).
    - Dynamically formats dates across the current month using days `[1, 4, 7, 10, 14, 18, 22, 26]` of `date.today()` in `YYYY-MM-DD` format (safe for every month, including February).
  - Commits and closes the connection in `try...finally`.

Proposed implementation:

```python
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
```

---

### Application Startup

Import `get_db`, `init_db`, and `seed_db` in `app.py` and invoke `init_db()` and `seed_db()` inside `app.app_context()` on startup while leaving all existing and placeholder routes unchanged.

#### [MODIFY] [app.py](file:///D:/programming/campusx/claude%20code%20tutorial/expense-tracker/app.py)

```diff
 from flask import Flask, render_template
+from database.db import get_db, init_db, seed_db
 
 app = Flask(__name__)
 
+with app.app_context():
+    init_db()
+    seed_db()
+
 
 # ------------------------------------------------------------------ #
 # Routes                                                              #
```

---

## Verification Plan

### Automated Checks

Run inline Python verification commands (without creating extra files) after implementing the changes to validate every item in the spec's Definition of Done:

1. **Startup, schema, and seed data check**:
   ```bash
   python -c "import app; from database.db import get_db; from werkzeug.security import check_password_hash; c = get_db(); users = c.execute('SELECT * FROM users').fetchall(); expenses = c.execute('SELECT * FROM expenses').fetchall(); assert len(users) == 1 and users[0]['email'] == 'demo@spendly.com' and check_password_hash(users[0]['password_hash'], 'demo123'); assert len(expenses) == 8; cats = {r['category'] for r in expenses}; assert cats == {'Food','Transport','Bills','Health','Entertainment','Shopping','Other'}; print('OK:', len(users), 'user,', len(expenses), 'expenses')"
   ```
2. **Idempotency check** (repeated `init_db()` and `seed_db()` calls do not fail or duplicate rows):
   ```bash
   python -c "from database.db import init_db, seed_db, get_db; init_db(); seed_db(); init_db(); seed_db(); c = get_db(); assert c.execute('SELECT COUNT(*) FROM users').fetchone()[0] == 1; assert c.execute('SELECT COUNT(*) FROM expenses').fetchone()[0] == 8; print('Idempotency OK')"
   ```
3. **Constraint & cascade enforcement check** (unique `email` and foreign key `user_id` raise `sqlite3.IntegrityError`, and `ON DELETE CASCADE` removes child expenses when a user is deleted in a test transaction):
   ```bash
   python -c "import sqlite3; from database.db import get_db; c = get_db(); \
   try: c.execute('INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)', ('Dup', 'demo@spendly.com', 'x')); assert False \
   except sqlite3.IntegrityError: print('UNIQUE OK'); \
   try: c.execute('INSERT INTO expenses (user_id, amount, category, date) VALUES (?, ?, ?, ?)', (99999, 10.0, 'Food', '2026-12-01')); assert False \
   except sqlite3.IntegrityError: print('FK OK'); \
   cur = c.execute('INSERT INTO users (name, email, password_hash) VALUES (?, ?, ?)', ('Temp', 'temp@spendly.com', 'x')); uid = cur.lastrowid; \
   c.execute('INSERT INTO expenses (user_id, amount, category, date) VALUES (?, ?, ?, ?)', (uid, 50.0, 'Food', '2026-12-01')); \
   c.execute('DELETE FROM users WHERE id = ?', (uid,)); \
   assert c.execute('SELECT COUNT(*) FROM expenses WHERE user_id = ?', (uid,)).fetchone()[0] == 0; \
   c.rollback(); print('CASCADE OK')"
   ```
4. **Flask route smoke check** (ensure `/` and existing routes return `200` via Flask's test client):
   ```bash
   python -c "from app import app; client = app.test_client(); assert client.get('/').status_code == 200; assert client.get('/login').status_code == 200; print('Routes OK')"
   ```

### Manual Verification

1. Run `python app.py` and confirm the server starts on port `5001` without errors and `expense_tracker.db` is created in the project root.
2. Open `http://127.0.0.1:5001/` in a browser (or check `git status`) to verify existing pages still render and `expense_tracker.db` remains untracked by git.
