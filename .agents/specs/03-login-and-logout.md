# Spec: Login and Logout

## Overview
Implement user authentication (`POST /login`) and session termination (`/logout`) so registered Spendly users (including the seeded demo user) can sign in with their email and password, maintain an authenticated Flask session across requests, see their signed-in state in the navigation bar, and sign out cleanly. This feature builds directly on the `users` table from Step 1 and account registration (`app.secret_key`, password hashing, and flash messaging) from Step 2, and provides the session foundation (`session["user_id"]`, `login_required`) needed for the profile and expense-tracking steps that follow.

## Depends on
- Step 1 — Database setup (`.agents/specs/01-database-setup.md`): `get_db()`, `init_db()`, `seed_db()`, and the `users` table in `database/db.py`.
- Step 2 — Registration (`.agents/specs/02-registration.md`): `app.secret_key` configuration, Werkzeug password hashing, and flashed message rendering in `templates/login.html`.

## Routes
- `GET /login` — render the sign-in form (`templates/login.html`), or redirect (`302`) to `/` if a user is already signed in — public
- `POST /login` — normalize `email`, validate non-empty credentials, verify password against `users.password_hash`, populate Flask `session` (`user_id`, `user_name`), and redirect (`302`) to `/` (re-rendering `login.html` with `error` on invalid credentials) — public
- `GET /logout` — clear the Flask `session`, flash a sign-out confirmation message, and redirect (`302`) to `/login` — logged-in (redirects cleanly to `/login` if not signed in)

## Database changes
No database changes.

Verified against `database/db.py`: the `users` table already includes `id`, `name`, `email` (`UNIQUE NOT NULL`), and `password_hash` (`NOT NULL`), and `seed_db()` already creates the demo account (`demo@spendly.com` / `demo123`).

## Templates
- **Create:** None (`templates/login.html` and `templates/base.html` already exist).
- **Modify:**
  - `templates/base.html` — update `.nav-links` to reflect authentication state: when `session.get("user_id")` is set, display the signed-in user's name / link to `/profile` and a `Sign out` link to `url_for('logout')`; when signed out, continue showing `Sign in` and `Get started`.
  - `templates/login.html` — preserve submitted `email` on failed `POST` (`value="{{ email or '' }}"`, never echoing `password`), and add `autocomplete="username"` / `autocomplete="current-password"` attributes.

## Files to change
- `app.py` — import `session` from `flask`, `functools.wraps`, and `check_password_hash` from `werkzeug.security`; add a reusable `login_required` decorator for upcoming protected routes; implement `GET`/`POST` handling on `/login`; replace the `/logout` stub with session clearing and redirect to `url_for("login")`; optionally redirect already-authenticated users from `/login` and `/register` to `url_for("landing")`.
- `templates/base.html` — conditionally render authenticated vs. guest navigation links in the navbar.
- `templates/login.html` — preserve `email` value on validation/authentication failure and add standard `autocomplete` attributes.
- `static/css/style.css` — add styles for any authenticated navbar elements (e.g., signed-in user label/link) using existing CSS variables and ensure the `Sign out` action stays accessible on mobile (`max-width: 600px`).
- `GEMINI.md` — update route status for `POST /login` and `/logout` once implemented.

## Files to create
- `tests/test_auth.py` — pytest tests covering `GET /login`, valid sign-in (including the seeded `demo@spendly.com` account and email case-insensitivity), invalid password / unknown email rejection, empty field handling, session persistence in the navbar, already-logged-in redirect, and `/logout` clearing the session.

## New dependencies
No new dependencies.

Uses existing installed packages (`Flask`, `werkzeug.security`, `sqlite3`, `pytest`, `pytest-flask`).

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only (`?` placeholders via `sqlite3`, never string formatting or f-strings in SQL)
- Passwords hashed with werkzeug (`werkzeug.security.check_password_hash` against stored `generate_password_hash` values; never store, echo, or log plaintext passwords)
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Always close database connections (`try ... finally: conn.close()`) and rely on `get_db()` from `database/db.py`
- Normalize email (`email.strip().lower()`) before querying `users`
- Return a generic authentication error (`"Invalid email or password."`) when either the email is missing from `users` or the password check fails, so registered emails are not enumerated
- Call `session.clear()` before setting `session["user_id"]` and `session["user_name"]` on login, and on logout
- Keep vanilla JS only (no frontend frameworks or build tools)

## Definition of done
- [ ] Starting the app (`python app.py`) and visiting `GET /login` renders the sign-in form without errors.
- [ ] Submitting `POST /login` with the seeded demo credentials (`demo@spendly.com` / `demo123`, or uppercase email casing) sets the Flask session and redirects (`302`) to `/`.
- [ ] Submitting `POST /login` with a newly registered account's credentials (from `/register`) signs in successfully and redirects (`302`) to `/`.
- [ ] Submitting `POST /login` with an unknown email, wrong password, or empty email/password re-renders `login.html` with `.auth-error`, preserves the submitted `email` without echoing `password`, and leaves the user unauthenticated.
- [ ] While signed in, pages extending `base.html` display the user's name (linking to `/profile`) and a `Sign out` link instead of `Sign in` / `Get started`.
- [ ] Visiting `/logout` clears the session, redirects (`302`) to `/login`, displays `"You have been signed out."`, and restores the guest `Sign in` / `Get started` links in the navbar.
- [ ] Running `pytest` passes all tests in `tests/test_register.py` and `tests/test_auth.py`.
