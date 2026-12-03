# Spec: Registration

## Overview
Implement user account registration so visitors can create a new Spendly account via the `/register` form (`POST /register`). This feature builds directly on the SQLite `users` table from Step 1 by validating user input, checking for duplicate email addresses, hashing passwords securely with `werkzeug.security`, persisting the new user record, and redirecting to `/login` for sign-in (Step 3).

## Depends on
- Step 1 — Database setup (`.agents/specs/01-database-setup.md`): `get_db()`, `init_db()`, and the `users` table in `database/db.py` must be in place.

## Routes
- `GET /register` — render the registration form (`templates/register.html`) — public (already exists, keep behavior)
- `POST /register` — validate `name`, `email`, and `password`, reject missing/invalid inputs or duplicate emails with an `error` message, hash the password, insert the user into `users`, flash a confirmation message, and redirect (`302`) to `/login` — public

## Database changes
No database changes.

Verified against `database/db.py`: the `users` table already defines `id INTEGER PRIMARY KEY AUTOINCREMENT`, `name TEXT NOT NULL`, `email TEXT UNIQUE NOT NULL`, `password_hash TEXT NOT NULL`, and `created_at TEXT DEFAULT (datetime('now'))`.

## Templates
- **Create:** None (`templates/register.html` already exists).
- **Modify:**
  - `templates/register.html` — preserve submitted `name` and `email` values on validation failure (`value="{{ name or '' }}"` and `value="{{ email or '' }}"`, never echoing `password`), and add `minlength="8"` on the password input to match the form placeholder (`Min. 8 characters`).
  - `templates/login.html` — render flashed messages (e.g., via `get_flashed_messages(with_categories=true)`) inside `.auth-card` so users redirected from registration see a confirmation banner.

## Files to change
- `app.py` — configure `app.secret_key` (reading `SECRET_KEY` from environment with a development fallback) to support `flash()`, and update `@app.route("/register", methods=["GET", "POST"])` to handle `POST` registration with input validation, email normalization (`strip().lower()`), duplicate-email detection, `generate_password_hash()`, parameterized `INSERT`, and redirect to `url_for("login")`.
- `templates/register.html` — preserve `name` and `email` values on failed `POST` re-render and add `minlength="8"` on `#password`.
- `templates/login.html` — display flashed `success` messages above the sign-in form.
- `static/css/style.css` — add `.auth-success` styling using existing CSS variables (`--accent-light`, `--accent`, `--border`, `--radius-sm`) for confirmation banners.
- `GEMINI.md` — update `POST /register` route status once implemented.

## Files to create
- `tests/test_register.py` — pytest tests covering `GET /register`, valid registration, password hashing in SQLite, duplicate email rejection, empty/whitespace field validation, and short password validation.

## New dependencies
No new dependencies.

Uses existing installed packages (`Flask`, `werkzeug.security`, `sqlite3`, `pytest`, `pytest-flask`).

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only (`?` placeholders via `sqlite3`, never string formatting or f-strings in SQL)
- Passwords hashed with werkzeug (`werkzeug.security.generate_password_hash`); never store or log plaintext passwords
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Always close database connections (`try ... finally: conn.close()`) and rely on `get_db()` from `database/db.py`
- Normalize email (`email.strip().lower()`) before checking uniqueness and inserting, and handle `sqlite3.IntegrityError` gracefully without exposing raw database errors to the user
- Enforce server-side validation regardless of HTML attributes: non-empty `name`, valid non-empty `email`, and `password` of at least 8 characters
- Keep vanilla JS only (no frontend frameworks or build tools)

## Definition of done
- [ ] Starting the app (`python app.py`) and visiting `GET /register` renders the registration page without errors.
- [ ] Submitting `POST /register` with empty `name`, empty `email`, invalid email format, or `password` shorter than 8 characters re-renders `register.html` with a clear `.auth-error` message and does not insert a row into `users`.
- [ ] Submitting `POST /register` with an email already in `users` (including `demo@spendly.com` or different casing like `DEMO@SPENDLY.COM`) re-renders `register.html` with a clear duplicate-email `.auth-error` message and does not create a duplicate row.
- [ ] Submitting `POST /register` with valid `name`, unique `email`, and `password` (>= 8 chars) inserts a new row into `users` with a Werkzeug password hash (`password_hash != password`) and redirects (`302`) to `/login`.
- [ ] After redirecting to `/login`, a confirmation banner is displayed above the sign-in form.
- [ ] Running `pytest` passes all registration tests in `tests/test_register.py`.
