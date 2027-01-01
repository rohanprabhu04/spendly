# Spec: Date Filter

## Overview
Move all expense summary statistics and the category-wise breakdown from the user profile page (`/profile`) to the authenticated expense ledger (`/expenses`), and add date-range filtering to `/expenses` so every metric—the summary cards, category breakdown, and expense table—updates together for the selected period. Building on the expense CRUD routes from Step 5, this keeps `/profile` focused strictly on account identity and credentials while turning `/expenses` into Spendly's complete, filterable spending view with no new routes, database changes, or client-side dependencies.

## Depends on
- Step 1 — Database setup (`.agents/specs/01-database-setup.md`): `get_db()` and the `expenses` table (`date` stored in `YYYY-MM-DD` format) in `database/db.py`.
- Step 3 — Login and Logout (`.agents/specs/03-login-and-logout.md`): `login_required` decorator and `session["user_id"]`.
- Step 4 — Profile Page Design (`.agents/specs/04-profile-page-design.md`): summary cards, category breakdown markup/styles, `_build_category_breakdown()`, and `templates/profile.html`.
- Step 5 — Expense CRUD Routes (`.agents/specs/05-expense-crud-routes.md`): `GET /expenses`, `_format_inr()`, `_user_exists()`, `templates/expenses.html`, and `static/css/expenses.css`.

## Routes
No new routes.

Updates two existing logged-in routes:
- `GET /expenses` — accept optional `start_date` and `end_date` query parameters (`YYYY-MM-DD`), validate them server-side, apply parameterized `date >= ?` / `date <= ?` filters across the expense list query, summary aggregates (`total_count`, `total_spent`, `month_spent`), and `Expenses by category` breakdown (`GROUP BY category`), compute quick-preset ranges (`All time`, `This month`, `Last month`, `Last 7 days`), and render `templates/expenses.html` — logged-in (`@login_required`)
- `GET /profile` (and `POST /profile` re-renders) — remove all expense summary and category breakdown queries and context variables so `/profile` renders only user account details, `Edit profile`, and `Change password` — logged-in (`@login_required`)

## Database changes
No database changes.

Verified against `database/db.py`:
- `expenses.date` is `TEXT NOT NULL` and all inserted/seeded/updated rows use ISO-8601 `YYYY-MM-DD` strings, which sort and compare chronologically in SQLite (`>=`, `<=`).

## Templates
- **Create:** None (`templates/expenses.html` and `templates/profile.html` already exist).
- **Modify:**
  - `templates/profile.html` — remove the `.profile-stats` 3-card expense summary strip (`Recorded expenses`, `All-time spent`, `This month`) and the `Expenses by category` breakdown card (`.category-card`), keeping only the profile header card (including the `Manage expenses` link), `Edit profile` form, and `Change password` form.
  - `templates/expenses.html` — add the moved 3-card expense summary strip (`Recorded expenses`, `Total spent`, `This month`) and the `Expenses by category` breakdown section (category name, entry count, `₹` total, share percentage, and progress bar); add a `GET` date-filter bar (`action="{{ url_for('expenses') }}"`) with `start_date` and `end_date` `<input type="date">` fields, an `Apply filter` button, a `Clear` link, and quick-preset links (`All time`, `This month`, `Last month`, `Last 7 days`); display an inline `.auth-error` alert when invalid filter dates are submitted; and show filter-aware empty states when zero rows match the active date range.

## Files to change
- `app.py` — simplify profile data loading (`_get_user_by_id` / `_render_profile`) so `/profile` queries only `users` and renders no expense stats; add a date-filter parsing/validation helper (validating `YYYY-MM-DD` via `datetime.strptime`, rejecting `start_date > end_date`, and building preset bounds from `date.today()`); and update `expenses()` (`GET /expenses`) to apply the same parameterized `user_id = ?` + optional `date >= ?` / `date <= ?` clauses to the expense rows, summary aggregates (`total_count`, `total_spent`, `month_spent`), and `_build_category_breakdown()`.
- `templates/profile.html` — remove the expense summary strip and category breakdown section.
- `templates/expenses.html` — add the date-range filter form, preset links, validation error alert, moved 3-card summary strip, moved `Expenses by category` breakdown, and filter-specific empty states.
- `static/css/profile.css` — remove unused `.profile-stats`, `.stat-card*`, `.category-*` styles moved out of `profile.html`.
- `static/css/expenses.css` — add styles for the date-filter bar, quick-preset chips/active states, moved 3-card summary strip, and `Expenses by category` breakdown using existing CSS variables from `static/css/style.css`, including responsive stacking at `900px` and `600px`.
- `tests/test_profile.py` — update assertions to verify `/profile` displays account details and forms without any expense summary counts, `₹` totals, or category breakdown.
- `tests/test_expenses.py` — update assertions that previously checked `/profile` after add/edit/delete so they verify updated counts, `₹` totals, and category breakdown on `/expenses`.
- `GEMINI.md` — update the `/profile` and `/expenses` descriptions under **Implemented** routes to reflect that expense stats and date filtering live on `/expenses`.

## Files to create
- `tests/test_date_filter.py` — pytest tests covering unauthenticated redirect on `GET /expenses?start_date=...`, filtering by `start_date` only, `end_date` only, inclusive closed range (`start_date` and `end_date`), quick-preset ranges, dynamic updates across the summary strip, `Expenses by category` breakdown (including recalculated `₹` totals, counts, and `%` shares), and ledger table, user isolation in filtered queries and stats, filtered empty state vs. unseeded empty state, invalid date format / inverted range (`start_date > end_date`) error handling, and confirmation that `/profile` contains no expense stats.

## New dependencies
No new dependencies.

Uses existing installed packages (`Flask`, `sqlite3`, `datetime`, `pytest`, `pytest-flask`).

## Rules for implementation
- No SQLAlchemy or ORMs
- Parameterised queries only
- Passwords hashed with werkzeug
- Use CSS variables — never hardcode hex values
- All templates extend `base.html`
- Protect both `/profile` and `/expenses` with `@login_required` and always scope every SQL query on `expenses` with `user_id = ?` bound to `session["user_id"]`
- Always close database connections (`try ... finally: conn.close()`) using `get_db()` from `database/db.py`
- Validate `start_date` and `end_date` strictly as `YYYY-MM-DD` calendar dates on the server side; if either date is malformed or `start_date > end_date`, render a clear `.auth-error` banner, preserve the entered filter inputs, and never build raw SQL strings
- Apply the exact same date filter predicates to the expense ledger rows, the summary strip (`total_count`, `total_spent`, `month_spent`), and the `Expenses by category` breakdown (`GROUP BY category`) so all displayed numbers on `/expenses` stay consistent
- Keep all date-filter controls, presets, summary cards, and category progress bars implemented with semantic HTML (`<form method="GET">`, `<a>` links) and CSS only — no JS frameworks, external datepicker/chart libraries, or build tools
- Keep profile-only CSS in `static/css/profile.css` and expense-page CSS in `static/css/expenses.css` without breaking shared styles in `static/css/style.css`

## Definition of done
- [ ] Visiting `GET /profile` while signed in displays account identity, `Manage expenses` link, `Edit profile`, and `Change password`, with zero expense counts, `₹` totals, or `Expenses by category` sections.
- [ ] Visiting `GET /expenses?start_date=2026-01-01` while signed out flashes `"Please sign in to continue."` and redirects (`302`) to `/login`.
- [ ] Signing in as `demo@spendly.com` (`demo123`) and visiting `GET /expenses` without query parameters renders the 3-card summary strip (`8`, `₹4,769.25`, current-month spend), the `Expenses by category` breakdown for all 7 seeded categories, and all 8 seeded expense rows.
- [ ] Filtering on `/expenses` by `start_date` only, `end_date` only, or both `start_date` and `end_date` (inclusive on both bounds) filters the expense table and recalculates the summary cards (`Recorded expenses`, `Total spent`, `This month`) and `Expenses by category` totals, counts, and `%` shares to match only the filtered expenses owned by the signed-in user.
- [ ] Clicking a quick preset link (`This month`, `Last month`, `Last 7 days`, `All time`) applies the expected date bounds in the URL, highlights the active preset, and updates all stats and rows on `/expenses`.
- [ ] Filtering to a date range with no matching entries displays `0` and `₹0.00` in the summary strip and a clear filtered empty-state message with a `Clear filter` link back to `/expenses`.
- [ ] Submitting an invalid date string (e.g., `2026-02-30` or `not-a-date`) or an inverted range (`start_date > end_date`) displays an `.auth-error` message, preserves the entered inputs, and does not crash.
- [ ] Both `/profile` and `/expenses` (including the date filter bar, summary cards, category breakdown, and table) stack cleanly on mobile (`<= 600px`) and tablet (`<= 900px`) viewports without horizontal overflow.
- [ ] Running `pytest` passes all tests in `tests/test_register.py`, `tests/test_auth.py`, `tests/test_profile.py`, `tests/test_expenses.py`, and `tests/test_date_filter.py`.
