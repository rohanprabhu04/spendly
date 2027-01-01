import calendar
import html as html_lib
import os
import re
import sys
from datetime import date, timedelta

import pytest
from flask import url_for

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database.db as db
from app import app


@pytest.fixture
def client(tmp_path, monkeypatch):
    """Provide a Flask test client backed by an isolated temporary SQLite database."""
    test_db_path = str(tmp_path / "test_expense_tracker.db")
    monkeypatch.setattr(db, "DB_PATH", test_db_path)

    db.init_db()
    db.seed_db()

    app.config["TESTING"] = True
    with app.test_client() as test_client:
        yield test_client


def _url(endpoint, **values):
    """Build an application URL via Flask's url_for within a request context."""
    with app.test_request_context():
        return url_for(endpoint, **values)


def _sign_in_demo(client):
    """Authenticate as the seeded demo user."""
    return client.post(
        _url("login"),
        data={"email": "demo@spendly.com", "password": "demo123"},
        follow_redirects=False,
    )


def _register_and_login(
    client,
    name="Riya Verma",
    email="riya@example.com",
    password="securepassword1",
):
    """Register a fresh user account and sign in as that user."""
    client.post(
        _url("register"),
        data={"name": name, "email": email, "password": password},
    )
    return client.post(
        _url("login"),
        data={"email": email, "password": password},
        follow_redirects=False,
    )


def _insert_expense(user_id, amount, category, expense_date, description):
    """Insert an expense row using parameterized SQL for test setup."""
    conn = db.get_db()
    try:
        conn.execute(
            """
            INSERT INTO expenses (user_id, amount, category, date, description)
            VALUES (?, ?, ?, ?, ?)
            """,
            (user_id, amount, category, expense_date, description),
        )
        conn.commit()
    finally:
        conn.close()


class TestAuthAndSessionGuards:
    """Verify authentication and session protections on /expenses and /profile."""

    def test_expenses_date_filter_redirects_unauthenticated_to_login(self, client):
        filtered_url = f"{_url('expenses')}?start_date=2026-01-01&end_date=2026-01-31"
        res = client.get(filtered_url, follow_redirects=False)

        assert res.status_code == 302, "Expected redirect when accessing filtered /expenses unauthenticated"
        assert res.headers["Location"].endswith(_url("login")), "Expected redirect target to be /login"

        login_html = client.get(_url("login")).get_data(as_text=True)
        assert "Please sign in to continue." in login_html, "Expected auth flash message on login page"

    def test_profile_requires_login_on_get_and_post(self, client):
        get_res = client.get(_url("profile"), follow_redirects=False)
        assert get_res.status_code == 302, "Expected 302 redirect on unauthenticated GET /profile"
        assert get_res.headers["Location"].endswith(_url("login")), "Expected redirect to /login"

        post_res = client.post(
            _url("profile"),
            data={"action": "update_name", "name": "Unauthorized"},
            follow_redirects=False,
        )
        assert post_res.status_code == 302, "Expected 302 redirect on unauthenticated POST /profile"
        assert post_res.headers["Location"].endswith(_url("login")), "Expected redirect to /login"

    def test_expenses_with_filter_clears_stale_session(self, client):
        with client.session_transaction() as sess:
            sess["user_id"] = 9999
            sess["user_name"] = "Missing User"

        res = client.get(f"{_url('expenses')}?start_date=2026-01-01", follow_redirects=False)
        assert res.status_code == 302, "Expected redirect for stale user session"
        assert res.headers["Location"].endswith(_url("login")), "Expected redirect to /login"

        with client.session_transaction() as sess:
            assert "user_id" not in sess, "Expected stale user_id to be cleared from session"
            assert "user_name" not in sess, "Expected stale user_name to be cleared from session"


class TestProfileExcludesExpenseStats:
    """Verify /profile focuses strictly on account identity and credentials."""

    def test_profile_get_has_no_expense_stats_or_category_breakdown(self, client):
        _sign_in_demo(client)

        res = client.get(_url("profile"))
        assert res.status_code == 200, "Expected 200 OK on authenticated GET /profile"
        html = res.get_data(as_text=True)

        assert "Demo User" in html, "Expected user name on profile page"
        assert "demo@spendly.com" in html, "Expected user email on profile page"
        assert "Manage expenses" in html, "Expected Manage expenses link on profile page"
        assert "Edit profile" in html, "Expected Edit profile section on profile page"
        assert "Change password" in html, "Expected Change password section on profile page"

        for removed_text in (
            "Recorded expenses",
            "All-time spent",
            "Total spent",
            "This month",
            "Expenses by category",
            "₹4,769.25",
        ):
            assert removed_text not in html, f"Did not expect '{removed_text}' on /profile"

    def test_profile_post_rerender_has_no_expense_stats_or_category_breakdown(self, client):
        _sign_in_demo(client)

        res = client.post(
            _url("profile"),
            data={"action": "update_name", "name": "   "},
        )
        assert res.status_code == 200, "Expected 200 re-render on invalid POST /profile"
        html = res.get_data(as_text=True)

        assert "Full name is required." in html, "Expected validation error on blank name"
        assert "Edit profile" in html, "Expected Edit profile form on re-render"
        assert "Change password" in html, "Expected Change password form on re-render"
        assert "Recorded expenses" not in html, "Did not expect expense stats on POST /profile re-render"
        assert "Expenses by category" not in html, "Did not expect category breakdown on POST /profile re-render"
        assert "₹4,769.25" not in html, "Did not expect expense totals on POST /profile re-render"


class TestExpensesUnfilteredAndFilterControls:
    """Verify unfiltered /expenses renders moved summary cards, breakdown, rows, and filter UI."""

    def test_expenses_unfiltered_renders_summary_categories_rows_and_filter_bar(self, client):
        _sign_in_demo(client)

        res = client.get(_url("expenses"))
        assert res.status_code == 200, "Expected 200 OK on authenticated GET /expenses"
        html = res.get_data(as_text=True)

        assert "Recorded expenses" in html, "Expected Recorded expenses summary card"
        assert "Total spent" in html, "Expected Total spent summary card"
        assert "This month" in html, "Expected This month summary card"
        assert ">8<" in html, "Expected 8 recorded expenses for demo user"
        assert "8 entries" in html, "Expected 8 entries label"
        assert "₹4,769.25" in html, "Expected ₹4,769.25 total for seeded demo expenses"

        assert "Expenses by category" in html, "Expected Expenses by category section"
        for category in db.CATEGORIES:
            assert category in html, f"Expected seeded category '{category}' in breakdown"

        for seeded_desc in (
            "Morning coffee and breakfast",
            "Metro card recharge",
            "Monthly broadband bill",
            "Pharmacy vitamins and checkup",
            "Movie tickets and snacks",
            "Running shoes",
            "Stationery and notebook",
            "Dinner takeout",
        ):
            assert seeded_desc in html, f"Expected seeded row '{seeded_desc}' in ledger"

        assert 'name="start_date"' in html, "Expected start_date input on /expenses"
        assert 'name="end_date"' in html, "Expected end_date input on /expenses"
        assert "Apply filter" in html, "Expected Apply filter submit button"
        for preset_label in ("All time", "This month", "Last month", "Last 7 days"):
            assert preset_label in html, f"Expected '{preset_label}' quick preset link"


class TestExpensesDateFiltering:
    """Verify start_date, end_date, closed-range, and edge filtering on /expenses."""

    def test_filter_closed_range_inclusive_updates_cards_categories_and_rows(self, client):
        _sign_in_demo(client)
        today = date.today()
        start = today.replace(day=4).isoformat()
        end = today.replace(day=10).isoformat()

        # Seeded days 4, 7, 10 -> Transport 120.00, Bills 1499.00, Health 650.00 (total 2269.00)
        res = client.get(f"{_url('expenses')}?start_date={start}&end_date={end}")
        assert res.status_code == 200, "Expected 200 OK for valid closed date range"
        html = res.get_data(as_text=True)

        assert "3 entries (filtered)" in html, "Expected filtered entry count label"
        assert ">3<" in html, "Expected Recorded expenses card to show 3"
        assert "₹2,269.00" in html, "Expected Total spent and This month cards to reflect ₹2,269.00"
        assert f'value="{start}"' in html, "Expected start_date input value to be preserved"
        assert f'value="{end}"' in html, "Expected end_date input value to be preserved"
        assert "Clear" in html, "Expected Clear link when filter is active"

        assert "Metro card recharge" in html, "Expected boundary start_date row (day 4)"
        assert "Monthly broadband bill" in html, "Expected in-range row (day 7)"
        assert "Pharmacy vitamins and checkup" in html, "Expected boundary end_date row (day 10)"
        assert "Morning coffee and breakfast" not in html, "Expected day 1 row to be excluded"
        assert "Movie tickets and snacks" not in html, "Expected day 14 row to be excluded"

        assert "66.1%" in html, "Expected recalculated Bills share (1499 / 2269)"
        assert "28.6%" in html, "Expected recalculated Health share (650 / 2269)"
        assert "5.3%" in html, "Expected recalculated Transport share (120 / 2269)"
        assert "Shopping" not in html, "Expected out-of-range category Shopping to be excluded"
        assert "Entertainment" not in html, "Expected out-of-range category Entertainment to be excluded"

    def test_filter_single_day_range_is_inclusive(self, client):
        _sign_in_demo(client)
        day_seven = date.today().replace(day=7).isoformat()

        res = client.get(f"{_url('expenses')}?start_date={day_seven}&end_date={day_seven}")
        assert res.status_code == 200, "Expected 200 OK when start_date equals end_date"
        html = res.get_data(as_text=True)

        assert "1 entry (filtered)" in html, "Expected singular filtered count for 1 matching row"
        assert ">1<" in html, "Expected Recorded expenses card to show 1"
        assert "₹1,499.00" in html, "Expected ₹1,499.00 total for day 7 expense"
        assert "100.0%" in html, "Expected single matching category to have 100.0% share"
        assert "Monthly broadband bill" in html, "Expected day 7 expense row"
        assert "Metro card recharge" not in html, "Expected non-matching rows to be excluded"

    def test_filter_start_date_only_inclusive(self, client):
        _sign_in_demo(client)
        start_only = date.today().replace(day=22).isoformat()

        # Days 22 and 26 -> Other 320.00 + Food 185.00 = 505.00
        res = client.get(f"{_url('expenses')}?start_date={start_only}")
        assert res.status_code == 200, "Expected 200 OK when filtering with start_date only"
        html = res.get_data(as_text=True)

        assert "2 entries (filtered)" in html, "Expected 2 filtered entries from day 22 onward"
        assert "₹505.00" in html, "Expected ₹505.00 total from day 22 onward"
        assert "Stationery and notebook" in html, "Expected inclusive start_date boundary row"
        assert "Dinner takeout" in html, "Expected later row to be included"
        assert "Running shoes" not in html, "Expected day 18 row before start_date to be excluded"

    def test_filter_end_date_only_inclusive(self, client):
        _sign_in_demo(client)
        end_only = date.today().replace(day=4).isoformat()

        # Days 1 and 4 -> Food 245.50 + Transport 120.00 = 365.50
        res = client.get(f"{_url('expenses')}?end_date={end_only}")
        assert res.status_code == 200, "Expected 200 OK when filtering with end_date only"
        html = res.get_data(as_text=True)

        assert "2 entries (filtered)" in html, "Expected 2 filtered entries through day 4"
        assert "₹365.50" in html, "Expected ₹365.50 total through day 4"
        assert "Morning coffee and breakfast" in html, "Expected earlier row to be included"
        assert "Metro card recharge" in html, "Expected inclusive end_date boundary row"
        assert "Monthly broadband bill" not in html, "Expected day 7 row after end_date to be excluded"

    def test_filter_recalculates_same_category_aggregation(self, client):
        _sign_in_demo(client)
        day_one = date.today().replace(day=1).isoformat()

        # Unfiltered has 2 Food entries (₹430.50); filtering to day 1 leaves 1 Food entry (₹245.50)
        res = client.get(f"{_url('expenses')}?start_date={day_one}&end_date={day_one}")
        assert res.status_code == 200, "Expected 200 OK on single-day filter"
        html = res.get_data(as_text=True)

        assert "1 entry" in html, "Expected Food category count to recalculate from 2 entries to 1 entry"
        assert "2 entries" not in html, "Did not expect unfiltered Food 2 entries count"
        assert "₹245.50" in html, "Expected Food category total to recalculate to ₹245.50"
        assert "₹430.50" not in html, "Did not expect unfiltered Food total ₹430.50"
        assert "100.0%" in html, "Expected Food share to recalculate to 100.0%"

    def test_empty_query_params_behave_as_unfiltered(self, client):
        _sign_in_demo(client)

        res = client.get(f"{_url('expenses')}?start_date=&end_date=")
        assert res.status_code == 200, "Expected 200 OK when GET form is submitted with blank dates"
        html = res.get_data(as_text=True)

        assert "8 entries" in html, "Expected unfiltered 8 entries when query params are empty"
        assert "₹4,769.25" in html, "Expected unfiltered total ₹4,769.25"
        assert "Please enter valid dates" not in html, (
            "Did not expect date format validation error for blank GET form inputs"
        )
        assert "Start date cannot be after end date" not in html, (
            "Did not expect range validation error for blank GET form inputs"
        )


class TestDateFilterPresets:
    """Verify quick-preset links apply expected bounds, active state, and stats updates."""

    def test_all_time_and_this_month_presets(self, client):
        _sign_in_demo(client)
        today = date.today()
        prev_month_end = today.replace(day=1) - timedelta(days=1)
        prev_month_sample = prev_month_end.replace(day=15).isoformat()

        _insert_expense(1, 800.00, "Food", prev_month_sample, "Last month groceries")

        all_res = client.get(_url("expenses"))
        assert all_res.status_code == 200, "Expected 200 OK on unfiltered All time view"
        all_html = all_res.get_data(as_text=True)
        assert "9 entries" in all_html, "Expected All time view to include prior month entry"
        assert "₹5,569.25" in all_html, "Expected Total spent to include all 9 entries"
        assert "₹4,769.25" in all_html, "Expected This month card to reflect only current-month spend"
        assert "Last month groceries" in all_html, "Expected prior month entry in All time view"

        month_last_day = calendar.monthrange(today.year, today.month)[1]
        this_month_start = today.replace(day=1).isoformat()
        this_month_end = today.replace(day=month_last_day).isoformat()

        month_res = client.get(
            f"{_url('expenses')}?start_date={this_month_start}&end_date={this_month_end}"
        )
        assert month_res.status_code == 200, "Expected 200 OK on This month preset"
        month_html = month_res.get_data(as_text=True)
        assert "8 entries (filtered)" in month_html, "Expected 8 entries for This month preset"
        assert "₹4,769.25" in month_html, "Expected ₹4,769.25 total for This month preset"
        assert "Last month groceries" not in month_html, "Expected prior month entry excluded in This month"
        assert 'aria-current="true"' in month_html, "Expected active preset indicator on This month"

    def test_last_month_preset(self, client):
        _sign_in_demo(client)
        today = date.today()
        prev_month_end = today.replace(day=1) - timedelta(days=1)
        prev_month_start = prev_month_end.replace(day=1)
        prev_month_sample = prev_month_end.replace(day=15).isoformat()

        _insert_expense(1, 800.00, "Food", prev_month_sample, "Last month groceries")

        res = client.get(
            f"{_url('expenses')}?start_date={prev_month_start.isoformat()}&end_date={prev_month_end.isoformat()}"
        )
        assert res.status_code == 200, "Expected 200 OK on Last month preset"
        html = res.get_data(as_text=True)

        assert "1 entry (filtered)" in html, "Expected 1 entry in Last month preset"
        assert "₹800.00" in html, "Expected ₹800.00 Total spent for Last month preset"
        assert "₹0.00" in html, "Expected ₹0.00 in This month card when filtered to Last month"
        assert "100.0%" in html, "Expected 100.0% share for Food in Last month"
        assert "Last month groceries" in html, "Expected Last month entry in ledger"
        assert "Monthly broadband bill" not in html, "Expected current month entries excluded"
        assert 'aria-current="true"' in html, "Expected active preset indicator on Last month"

    def test_last_7_days_preset_link_and_filtering(self, client):
        _register_and_login(client)
        today = date.today()
        recent_date = (today - timedelta(days=2)).isoformat()
        old_date = (today - timedelta(days=20)).isoformat()

        conn = db.get_db()
        try:
            user_id = conn.execute(
                "SELECT id FROM users WHERE email = ?",
                ("riya@example.com",),
            ).fetchone()["id"]
        finally:
            conn.close()

        _insert_expense(user_id, 250.00, "Food", today.isoformat(), "Today lunch")
        _insert_expense(user_id, 150.00, "Transport", recent_date, "Recent cab")
        _insert_expense(user_id, 900.00, "Bills", old_date, "Old utility bill")

        base_html = client.get(_url("expenses")).get_data(as_text=True)
        match = re.search(
            r'<a\b[^>]*href="([^"]*)"[^>]*>(?:(?!</a>).)*?Last 7 days(?:(?!</a>).)*?</a>',
            base_html,
            flags=re.DOTALL,
        )
        assert match is not None, "Expected Last 7 days preset link with href on /expenses"
        preset_href = html_lib.unescape(match.group(1))
        assert "start_date=" in preset_href and f"end_date={today.isoformat()}" in preset_href, (
            "Expected Last 7 days link to include start_date and today's end_date"
        )

        res = client.get(preset_href)
        assert res.status_code == 200, "Expected 200 OK when following Last 7 days preset link"
        html = res.get_data(as_text=True)

        assert "2 entries (filtered)" in html, "Expected 2 recent entries in Last 7 days preset"
        assert "₹400.00" in html, "Expected ₹400.00 total in Last 7 days preset"
        assert "Today lunch" in html, "Expected today's expense in Last 7 days preset"
        assert "Recent cab" in html, "Expected 2-day-old expense in Last 7 days preset"
        assert "Old utility bill" not in html, "Expected 20-day-old expense excluded in Last 7 days"
        assert "62.5%" in html, "Expected Food share 62.5% (250 / 400)"
        assert "37.5%" in html, "Expected Transport share 37.5% (150 / 400)"
        assert 'aria-current="true"' in html, "Expected active preset indicator on Last 7 days"


class TestDateFilterEmptyStatesAndUserIsolation:
    """Verify filtered/unseeded empty states and strict per-user data isolation."""

    def test_filtered_empty_state_shows_zero_stats_and_clear_filter_link(self, client):
        _sign_in_demo(client)

        res = client.get(f"{_url('expenses')}?start_date=2020-01-01&end_date=2020-01-31")
        assert res.status_code == 200, "Expected 200 OK when date range has zero matches"
        html = res.get_data(as_text=True)

        assert "0 entries (filtered)" in html, "Expected 0 entries (filtered) indicator"
        assert ">0<" in html, "Expected Recorded expenses card to show 0"
        assert "₹0.00" in html, "Expected ₹0.00 totals when no rows match"
        assert "No expenses match this date range" in html, "Expected filtered empty-state heading/copy"
        assert "Clear filter" in html, "Expected Clear filter link back to /expenses"
        assert "No expenses recorded yet" not in html, (
            "Filtered empty state must be distinct from unseeded empty state"
        )

    def test_unseeded_new_user_empty_state_without_filter(self, client):
        _register_and_login(client)

        res = client.get(_url("expenses"))
        assert res.status_code == 200, "Expected 200 OK for new user with no expenses"
        html = res.get_data(as_text=True)

        assert "0 entries" in html, "Expected 0 entries for unseeded user"
        assert ">0<" in html, "Expected Recorded expenses card to show 0"
        assert "₹0.00" in html, "Expected ₹0.00 totals for unseeded user"
        assert "No expenses recorded yet" in html, "Expected unseeded empty-state message"

    def test_user_isolation_in_filtered_queries_cards_and_categories(self, client):
        _register_and_login(client)
        today = date.today()
        start = today.replace(day=1).isoformat()
        end = today.replace(day=26).isoformat()

        client.post(
            _url("add_expense"),
            data={
                "amount": "99.00",
                "category": "Other",
                "date": today.replace(day=12).isoformat(),
                "description": "Riya private expense",
            },
        )

        res = client.get(f"{_url('expenses')}?start_date={start}&end_date={end}")
        assert res.status_code == 200, "Expected 200 OK on filtered /expenses for second user"
        html = res.get_data(as_text=True)

        assert "1 entry (filtered)" in html, "Expected only second user's 1 expense in filtered count"
        assert "₹99.00" in html, "Expected only second user's ₹99.00 in summary cards"
        assert "100.0%" in html, "Expected 100.0% share for second user's sole category"
        assert "Riya private expense" in html, "Expected second user's expense row"

        assert "Monthly broadband bill" not in html, "Must not leak demo user's rows"
        assert "₹4,769.25" not in html, "Must not leak demo user's totals"
        assert "Bills" not in html, "Must not leak demo user's categories into breakdown"


class TestDateFilterValidationAndSecurity:
    """Verify invalid dates, inverted ranges, input preservation, and SQLi safety."""

    @pytest.mark.parametrize(
        ("start_val", "end_val", "expected_error"),
        [
            ("2026-02-30", "", "Please enter valid dates in YYYY-MM-DD format."),
            ("2025-02-29", "", "Please enter valid dates in YYYY-MM-DD format."),
            ("", "not-a-date", "Please enter valid dates in YYYY-MM-DD format."),
            ("2026-1-5", "", "Please enter valid dates in YYYY-MM-DD format."),
            ("01/15/2026", "", "Please enter valid dates in YYYY-MM-DD format."),
            ("2026-12-20", "2026-12-01", "Start date cannot be after end date."),
        ],
    )
    def test_invalid_date_inputs_render_auth_error_and_preserve_inputs(
        self, client, start_val, end_val, expected_error
    ):
        _sign_in_demo(client)

        res = client.get(f"{_url('expenses')}?start_date={start_val}&end_date={end_val}")
        assert res.status_code == 200, "Expected 200 OK with inline error on invalid filter input"
        html = res.get_data(as_text=True)

        assert "auth-error" in html, "Expected .auth-error alert banner on validation failure"
        assert expected_error in html, f"Expected validation message '{expected_error}'"
        if start_val:
            assert f'value="{start_val}"' in html, "Expected invalid start_date input to be preserved"
        if end_val:
            assert f'value="{end_val}"' in html, "Expected invalid end_date input to be preserved"

    @pytest.mark.parametrize(
        "payload",
        [
            "2026-01-01' OR '1'='1",
            "'; DROP TABLE expenses; --",
            "2026-01-01 UNION SELECT 1,2,3,4,5,6,7 --",
        ],
    )
    def test_sql_injection_payloads_rejected_safely(self, client, payload):
        _sign_in_demo(client)

        res = client.get(_url("expenses"), query_string={"start_date": payload})
        assert res.status_code == 200, "Expected safe 200 response for SQL injection payload"
        html = res.get_data(as_text=True)
        assert "Please enter valid dates in YYYY-MM-DD format." in html, (
            "Expected strict date validation to reject SQL injection string"
        )

        conn = db.get_db()
        try:
            count = conn.execute("SELECT COUNT(*) FROM expenses WHERE user_id = 1").fetchone()[0]
            assert count == 8, "Expected expenses table to remain intact"
        finally:
            conn.close()
