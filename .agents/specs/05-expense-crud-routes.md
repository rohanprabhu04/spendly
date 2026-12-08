# Spec: Expense CRUD Routes

## Overview
Implement the unimplemented expense management routes in `app.py` (`/expenses/add`, `/expenses/<int:id>/edit`, `/expenses/<int:id>/delete`) along with an authenticated expense listing view (`/expenses`) so signed-in Spendly users can view, create, edit, and delete their own expenses. This completes all remaining placeholder routes in `app.py`, connects directly to the `expenses` table and `CATEGORIES` tuple defined in `database/db.py`, and keeps the `/profile` summary metrics dynamically synchronized with every expense change.

## Depends on
- Step 1 — Database setup (`.agents/specs/01-database-setup.md`): `get_db()`, `CATEGORIES`, and the `expenses` table in `database/db.py`.
- Step 2 — Registration (`.agents/specs/02-registration.md`): Flask `secret_key` configuration and flash messaging.
- Step 3 — Login and Logout (`.agents/specs/03-login-and-logout.md`): `login_required` decorator and `session["user_id"]`.
- Step 4 — Profile Page Design (`.agents/specs/04-profile-page-design.md`): `_format_inr()`, `.auth-error`/`.auth-success` alert styling, and `/profile` aggregate expense summary integration.

## Routes
- `GET /expenses` — query all expenses belonging to `session["user_id"]` ordered by `date DESC, id DESC`, format amounts in `₹`, and render `templates/expenses.html` with links/actions to add, edit, and delete — logged-in (`@login_required`)
- `GET /expenses/add` — render the add-expense form (`templates/expense_form.html`) pre-populated with `CATEGORIES` from `database/db.py` and today's date as default — logged-in (`@login_required`)
- `POST /expenses/add` — validate `amount` (> 0 numeric), `category` (in `CATEGORIES`), `date` (`YYYY-MM-DD`), and optional `description`, insert into `expenses` for `session["user_id"]`, flash a confirmation message, and redirect (`302`) to `/expenses` (or re-render `expense_form.html` with `error` and preserved inputs if invalid) — logged-in (`@login_required`)
- `GET /expenses/<int:id>/edit` — fetch expense `id` scoped to `user_id = session["user_id"]` (returning `404` if missing or owned by another user) and render `templates/expense_form.html` pre-filled with the existing values — logged-in (`@login_required`)
- `POST /expenses/<int:id>/edit` — verify ownership (`id` and `user_id = session["user_id"]`, returning `404` otherwise), validate inputs, update the row in `expenses`, flash a confirmation message, and redirect (`302`) to `/expenses` (or re-render `expense_form.html` with `error` and preserved inputs if invalid) — logged-in (`@login_required`)
- `POST /expenses/<int:id>/delete` — verify ownership (`id` and `user_id = session["user_id"]`, returning `404` otherwise), delete the row from `expenses`, flash a confirmation message, and redirect (`302`) to `/expenses` — logged-in (`@login_required`, `POST`-only to prevent accidental or cross-site `GET` deletion)

## Database changes
No database changes.

Verified against `database/db.py`:
- `expenses` already provides `id`, `user_id` (`FOREIGN KEY (user_id) REFERENCES users (id) ON DELETE CASCADE`), `amount` (`REAL NOT NULL`), `category` (`TEXT NOT NULL`), `date` (`TEXT NOT NULL`), `description` (`TEXT`), and `created_at`.
- `CATEGORIES` already defines the canonical category list: `("Food", "Transport", "Bills", "Health", "Entertainment", "Shopping", "Other")`.

## Templates
- **Create:**
  - `templates/expenses.html` — extends `templates/base.html`; loads `static/css/expenses.css` in `{% block head %}`; displays flashed feedback banners, an "Add expense" CTA to `url_for('add_expense')`, a summary total in `₹`, an empty-state callout when no expenses exist, and the user's expense list/table with Edit links (`url_for('edit_expense', id=expense.id)`) and inline `POST` Delete forms (`url_for('delete_expense', id=expense.id)`).
  - `templates/expense_form.html` — extends `templates/base.html`; loads `static/css/expenses.css` in `{% block head %}`; shared form template for both adding and editing an expense (`amount` in `₹`, `category` select from `CATEGORIES`, `date` input `YYYY-MM-DD`, optional `description`), rendering inline `error` banners, preserving user input on validation failure, and providing a Cancel link back to `url_for('expenses')`.
- **Modify:**
  - `templates/base.html` — add an `Expenses` link (`url_for('expenses')`) in the authenticated `.nav-links` block alongside `Profile` and `Sign out`, with `aria-current="page"` when viewing expense routes.
  - `templates/profile.html` — add a quick link/button (e.g., "Manage expenses" / "Add expense") to `url_for('expenses')` and `url_for('add_expense')` in the hero actions or summary section so users can navigate directly from their profile hub.

## Files to change
- `app.py` — import `CATEGORIES` from `database.db`; add a shared expense validation helper (validating positive finite `amount`, membership in `CATEGORIES`, `YYYY-MM-DD` date parsing, and trimmed `description`); implement `GET /expenses` and replace the three placeholder stubs (`/expenses/add`, `/expenses/<int:id>/edit`, `/expenses/<int:id>/delete`) with `@login_required`, ownership-scoped SQL queries, and `try ... finally: conn.close()` blocks.
- `templates/base.html` — add the authenticated `Expenses` navigation link.
- `templates/profile.html` — add navigation actions linking to `/expenses` and `/expenses/add`.
- `GEMINI.md` — move `/expenses/add`, `/expenses/<int:id>/edit`, and `/expenses/<int:id>/delete` from **Placeholder Stubs** to **Implemented** routes (and document `/expenses`) once complete.

## Files to create
- `templates/expenses.html` — authenticated expense list view extending `base.html`.
- `templates/expense_form.html` — shared add/edit expense form extending `base.html`.
- `static/css/expenses.css` — page-specific styles for the expense list, category badges, action buttons, delete confirmation, and form layout using CSS variables from `static/css/style.css`, including responsive rules at `900px` and `600px`.
- `tests/test_expenses.py` — pytest tests covering unauthenticated redirects on all expense routes, listing user-scoped expenses on `GET /expenses`, adding valid and invalid expenses via `/expenses/add`, editing valid/invalid/other-user expenses via `/expenses/<id>/edit`, deleting own/other-user/nonexistent expenses via `POST /expenses/<id>/delete`, rejecting `GET /expenses/<id>/delete` (`405`), and verifying `/profile` summary totals update after add/edit/delete.

## New dependencies
No new dependencies.

Uses existing installed packages (`Flask`, `sqlite3`, `pytest`, `pytest-flask`).

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Protect every expense route with `@login_required` and scope every `SELECT`, `UPDATE`, and `DELETE` query to `WHERE id = ? AND user_id = ?` (using `session["user_id"]`) so users can never view, modify, or delete another user's expenses
- Return `404` when an expense `id` does not exist or does not belong to the signed-in user
- Enforce `methods=["POST"]` on `/expenses/<int:id>/delete` and render a `POST` form in `templates/expenses.html` (never delete records on `GET`)
- Always close database connections (`try ... finally: conn.close()`) using `get_db()` from `database/db.py`
- Validate `amount` as a finite positive number (`> 0`), `category` against `database.db.CATEGORIES`, and `date` as a valid `YYYY-MM-DD` calendar date on the server side
- Format all currency values in Indian Rupees (`₹`) and keep vanilla HTML/CSS/JS only (no frontend frameworks or build tools)
- Place all expense-page CSS in `static/css/expenses.css` loaded via `{% block head %}` so shared styles in `static/css/style.css` remain unaffected

## Definition of done
- [ ] Visiting `/expenses`, `/expenses/add`, `/expenses/<id>/edit`, or submitting `POST /expenses/<id>/delete` while signed out flashes `"Please sign in to continue."` and redirects (`302`) to `/login`.
- [ ] Signing in as `demo@spendly.com` (`demo123`) and visiting `GET /expenses` displays the 8 seeded expenses formatted in `₹` with category badges, dates, descriptions, and Edit/Delete controls.
- [ ] Submitting `POST /expenses/add` with valid amount, category, date, and description inserts the expense into SQLite, flashes confirmation, redirects (`302`) to `/expenses`, and updates `/profile` summary counts and `₹` totals.
- [ ] Submitting `POST /expenses/add` with zero/negative/non-numeric amount, invalid category, or invalid date re-renders `expense_form.html` with an error banner, preserves entered values, and inserts nothing into SQLite.
- [ ] Visiting `GET /expenses/<id>/edit` and submitting `POST /expenses/<id>/edit` for an owned expense updates the record in SQLite and redirects (`302`) to `/expenses`; attempting to view or edit another user's or nonexistent expense returns `404`.
- [ ] Submitting `POST /expenses/<id>/delete` for an owned expense deletes only that row and redirects (`302`) to `/expenses`; attempting to delete another user's or nonexistent expense returns `404`, and `GET /expenses/<id>/delete` returns `405`.
- [ ] The expense list and form pages stack cleanly on mobile (`<= 600px`) and tablet (`<= 900px`) viewports without horizontal overflow.
- [ ] Running `pytest` passes all existing tests and `tests/test_expenses.py`.
