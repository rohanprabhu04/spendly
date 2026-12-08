# Spec: Profile Page Design

## Overview
Implement the Spendly user profile page at `/profile` (replacing the Step 4 placeholder stub in `app.py`) with a dedicated, responsive page design that matches Spendly's existing visual system. The page gives signed-in users an account hub displaying their personal details (initials avatar, full name, email address, and member-since date), an expense activity summary and category-wise expense breakdown in Indian Rupees (`₹`) aggregated from their recorded expenses, and self-service forms to update their display name or change their password securely.

## Depends on
- Step 1 — Database setup (`.agents/specs/01-database-setup.md`): `get_db()` and the `users` and `expenses` tables in `database/db.py`.
- Step 2 — Registration (`.agents/specs/02-registration.md`): Werkzeug password hashing and flash messaging support.
- Step 3 — Login and Logout (`.agents/specs/03-login-and-logout.md`): `login_required` decorator, `session["user_id"]`, `session["user_name"]`, and the authenticated navbar link to `/profile` in `templates/base.html`.

## Routes
- `GET /profile` — query the signed-in user's record (`id`, `name`, `email`, `created_at`), overall expense summary (`total_count`, `total_spent`, `month_spent`), and per-category breakdown (`category`, `expense_count`, `category_total`, sorted by spend descending) from SQLite, then render `templates/profile.html` — logged-in (`@login_required`)
- `POST /profile` — process profile management submissions (`action="update_name"` to validate and update `users.name` and refresh `session["user_name"]`, or `action="change_password"` to verify `current_password`, validate `new_password` >= 8 characters and `confirm_password` match, hash with `generate_password_hash`, and update `users.password_hash`), flashing confirmation or re-rendering with an error message — logged-in (`@login_required`)

## Database changes
No database changes.

Verified against `database/db.py`:
- `users` already provides `id`, `name`, `email`, `password_hash`, and `created_at`.
- `expenses` already provides `id`, `user_id`, `amount`, `category`, `date`, `description`, and `created_at`.

## Templates
- **Create:**
  - `templates/profile.html` — extends `templates/base.html`; loads `static/css/profile.css` in `{% block head %}`; renders flash/validation feedback banners, a profile header card (initials badge, name, email, joined date), a 3-card expense summary strip (total expenses count, all-time total in `₹`, current-month spend in `₹`), an Expenses by Category breakdown section (category name, expense count, `₹` total, and proportional progress bar, with an empty state when no expenses exist), an Edit Profile form (display name update), and a Change Password form (current password, new password, confirm password), along with a sign-out link.
- **Modify:**
  - `templates/base.html` — add an active indicator class / `aria-current="page"` on the `.nav-user` link when `request.endpoint == 'profile'`.

## Files to change
- `app.py` — replace the `/profile` placeholder stub with `@app.route("/profile", methods=["GET", "POST"])` protected by `@login_required`; load the user, expense summary aggregates, and category-grouped totals (`GROUP BY category`) via `get_db()`; handle `update_name` and `change_password` actions with validation and `session["user_name"]` synchronization; if the user row for `session["user_id"]` does not exist, clear the session and redirect to `url_for("login")`.
- `templates/base.html` — add active state markup on `.nav-user` when viewing `/profile`.
- `GEMINI.md` — move `/profile` from placeholder stubs to implemented routes once complete.

## Files to create
- `templates/profile.html` — profile page markup extending `base.html`.
- `static/css/profile.css` — profile page layout, summary cards, category breakdown list and progress bars, avatar badge, and form card styles using CSS custom properties from `static/css/style.css`, including responsive rules at `900px` and `600px`.
- `tests/test_profile.py` — pytest tests covering unauthenticated redirect on `GET`/`POST /profile`, rendering user details, `₹` expense summary, and category-wise expense breakdown for the seeded demo user (plus zero-expense empty state), valid and invalid display name updates (including navbar/session refresh), valid and invalid password changes, and missing-user session cleanup.

## New dependencies
No new dependencies.

Uses existing installed packages (`Flask`, `werkzeug.security`, `sqlite3`, `pytest`, `pytest-flask`).

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Protect both `GET` and `POST` on `/profile` with `@login_required` and scope all SQL reads/updates to `session["user_id"]`
- Always close database connections (`try ... finally: conn.close()`) using `get_db()` from `database/db.py`
- Keep email read-only on the profile form in this step (or require explicit validation if changed later) so unique-email integrity from Steps 1–2 stays intact
- Format all currency values in Indian Rupees (`₹`) and use vanilla HTML/CSS/JS only (no frontend frameworks, chart libraries, or build tools — render category breakdown bars with semantic HTML and CSS)
- Place all profile-specific CSS in `static/css/profile.css` loaded via `{% block head %}` so existing `.hero-badge`, `.auth-*`, and `.legal-*` styles in `static/css/style.css` remain unaffected

## Definition of done
- [ ] Visiting `GET /profile` or submitting `POST /profile` while signed out flashes `"Please sign in to continue."` and redirects (`302`) to `/login`.
- [ ] Signing in as `demo@spendly.com` (`demo123`) and visiting `GET /profile` renders the user's name (`Demo User`), email (`demo@spendly.com`), member-since date, expense count (`8`), and `₹`-formatted all-time and current-month spend totals without errors.
- [ ] Visiting `GET /profile` as `demo@spendly.com` renders the Expenses by Category breakdown showing each seeded category (`Bills`, `Shopping`, `Health`, `Entertainment`, `Food`, `Other`, `Transport`) with its `₹` total, entry count, and share of spending; a user with zero expenses sees a clear empty state message.
- [ ] Submitting the Edit Profile form with a valid non-empty name updates `users.name` in SQLite, updates `session["user_name"]` so the navbar displays the new name immediately, and shows a confirmation banner; submitting a blank/whitespace name shows an error banner without modifying the database.
- [ ] Submitting the Change Password form with the correct current password and matching new passwords (>= 8 characters) updates `users.password_hash` with a Werkzeug hash, allowing subsequent login with the new password and rejecting the old password.
- [ ] Submitting the Change Password form with an incorrect current password, a new password shorter than 8 characters, or mismatched confirmation passwords shows a clear error banner and leaves `users.password_hash` unchanged.
- [ ] The profile page layout stacks cleanly on mobile (`<= 600px`) and tablet (`<= 900px`) viewports without horizontal overflow.
- [ ] Running `pytest` passes all tests in `tests/test_register.py`, `tests/test_auth.py`, and `tests/test_profile.py`.
