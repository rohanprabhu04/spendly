# Spendly — Expense Tracker

Personal expense tracking web application built with **Flask**, **SQLite**, **Jinja2**, and **vanilla HTML/CSS/JS**.

## Tech Stack

- **Backend**: Python, Flask (`3.1.3`), Werkzeug (`3.1.6`)
- **Database**: SQLite (`expense_tracker.db`, gitignored) via standard library `sqlite3`
- **Frontend**: Jinja2 templates, vanilla CSS, vanilla JavaScript (no JS/CSS frameworks or build step), Google Fonts (`DM Serif Display`, `DM Sans`)
- **Testing**: `pytest` (`8.3.5`) and `pytest-flask` (`1.3.0`) (no test suite added yet)

## Commands

```bash
# Install dependencies (inside a virtualenv)
pip install -r requirements.txt

# Run the Flask development server (port 5001, debug=True)
python app.py

# Run tests (once tests are added)
pytest
```

## Project Structure

- `app.py` — Flask application entrypoint (`app = Flask(__name__)`), routes, and development server (`port=5001`).
- `database/__init__.py` — Package marker for `database`.
- `database/db.py` — Database helper stub (Step 1). Intended to define:
  - `get_db()` — SQLite connection with `row_factory` and foreign keys enabled
  - `init_db()` — table creation using `CREATE TABLE IF NOT EXISTS`
  - `seed_db()` — sample development data
- `templates/` — Jinja2 templates:
  - `base.html` — Shared layout (sticky navbar, `main.main-content`, dark footer with `/terms` and `/privacy` links) and blocks: `title`, `head`, `content`, `scripts`.
  - `landing.html` — Marketing landing page (hero section with static preview card, 3-card features grid, CTA section, and `#how-it-works-modal` `<dialog>` with lazy-loaded YouTube embed).
  - `login.html` — Sign-in form (`POST /login` with `email`, `password`; renders `error` banner if provided).
  - `register.html` — Registration form (`POST /register` with `name`, `email`, `password`; renders `error` banner if provided).
  - `profile.html` — Authenticated user profile hub (`GET`/`POST /profile`; displays account info, edit-name form, and change-password form).
  - `expenses.html` — Authenticated expense ledger (`GET /expenses`; supports optional `start_date`/`end_date` filtering and presets across summary stats, category breakdown, and user-owned expense rows with `₹` totals and Edit/Delete actions).
  - `expense_form.html` — Shared Add/Edit expense form (`GET`/`POST /expenses/add`, `GET`/`POST /expenses/<int:id>/edit`).
  - `terms.html` — Terms and Conditions page.
  - `privacy.html` — Privacy Policy page.
- `static/css/style.css` — Shared design tokens (`:root` variables), layout, navbar/footer, auth forms (`.auth-*`, `.form-*`), legal pages (`.legal-*`), and responsive breakpoints (`900px`, `600px`).
- `static/css/landing.css` — Landing-page-only styles loaded after `style.css` via `{% block head %}` in `landing.html` (overrides `.hero*` classes and styles `.hero-preview` and `.video-modal`).
- `static/css/profile.css` — Profile-page-only styles loaded after `style.css` via `{% block head %}` in `profile.html`.
- `static/css/expenses.css` — Expense ledger and add/edit form styles loaded via `{% block head %}` in `expenses.html` and `expense_form.html`.
- `static/js/main.js` — Global JS file loaded by `base.html` (currently a placeholder comment).
- `requirements.txt` — Pinned Python dependencies.
- `landing page.png` — Reference mockup for the landing hero section.
- `prompt.txt` — Prompt log used while building the landing and legal pages.

## Routes Status (`app.py`)

**Implemented:**
- `/` (`GET`) → `landing()` (`landing.html`)
- `/register` (`GET`, `POST`) → `register()` (`register.html`; creates user account and redirects to `/login`)
- `/login` (`GET`, `POST`) → `login()` (`login.html`; authenticates user session and redirects to `/`)
- `/logout` (`GET`) → `logout()` (clears user session and redirects to `/login`)
- `/profile` (`GET`, `POST`) → `profile()` (`profile.html`; `@login_required` account details, name update, password change)
- `/expenses` (`GET`) → `expenses()` (`expenses.html`; `@login_required` date-filterable expense ledger, `₹` summary stats, and category breakdown)
- `/expenses/add` (`GET`, `POST`) → `add_expense()` (`expense_form.html`; `@login_required` create expense)
- `/expenses/<int:id>/edit` (`GET`, `POST`) → `edit_expense(id)` (`expense_form.html`; `@login_required` ownership-checked update)
- `/expenses/<int:id>/delete` (`POST`) → `delete_expense(id)` (`@login_required` ownership-checked delete)
- `/terms` (`GET`) → `terms()` (`terms.html`)
- `/privacy` (`GET`) → `privacy()` (`privacy.html`)

## Conventions & Guidelines

- **Vanilla JS only**: Do not introduce frontend frameworks, bundlers, or external JS libraries.
- **Template structure**: All pages extend `templates/base.html`. Put page-specific CSS in `{% block head %}` and page-specific scripts in `{% block scripts %}` (or `static/js/main.js` for shared behavior).
- **CSS cascade**: `static/css/style.css` defines shared tokens (`--ink`, `--paper`, `--accent: #1a472a`, `--accent-2: #c17f24`, `--danger: #c0392b`, `--font-display`, `--font-body`) and legacy `.hero*` styles (`.hero-badge` is also reused in `terms.html` and `privacy.html`). `static/css/landing.css` overrides `.hero*` only on `landing.html` — avoid breaking legal pages when editing `.hero-badge` in `style.css`.
- **Auth template contract**: `login.html` and `register.html` expect an optional `error` string context variable for displaying validation/authentication errors.
- **Currency & branding**: Brand name is **Spendly** (`◈`); currency formatting and copy use Indian Rupees (`₹`).
- **Database & secrets**: Keep `expense_tracker.db`, `.env`, and `venv/` untracked (already in `.gitignore`). Use `werkzeug.security` (already installed via `werkzeug`) for password hashing when implementing auth.
