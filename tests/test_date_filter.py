import calendar
import os
import sys
from datetime import date, timedelta

import pytest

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


def _sign_in_demo(client):
    return client.post(
        "/login",
        data={"email": "demo@spendly.com", "password": "demo123"},
        follow_redirects=False,
    )


def _register_and_login(client, name="Riya Verma", email="riya@example.com", password="securepassword1"):
    client.post(
        "/register",
        data={"name": name, "email": email, "password": password},
    )
    client.post(
        "/login",
        data={"email": email, "password": password},
    )


def test_date_filter_requires_login(client):
    res = client.get("/expenses?start_date=2026-01-01", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/login")

    login_html = client.get("/login").get_data(as_text=True)
    assert "Please sign in to continue." in login_html


def test_profile_contains_no_expense_stats_or_category_breakdown(client):
    _sign_in_demo(client)

    html = client.get("/profile").get_data(as_text=True)
    assert "Demo User" in html
    assert "Recorded expenses" not in html
    assert "All-time spent" not in html
    assert "Total spent" not in html
    assert "This month" not in html
    assert "Expenses by category" not in html
    assert "₹4,769.25" not in html


def test_filter_closed_date_range_updates_table_stats_and_categories(client):
    _sign_in_demo(client)
    today = date.today()
    start = today.replace(day=4).isoformat()
    end = today.replace(day=10).isoformat()

    # Seeded items on days 4, 7, 10:
    # Transport 120.00, Bills 1499.00, Health 650.00 -> Total 2269.00 (3 entries)
    res = client.get(f"/expenses?start_date={start}&end_date={end}")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    assert "3 entries (filtered)" in html
    assert ">3<" in html
    assert "₹2,269.00" in html
    assert f'value="{start}"' in html
    assert f'value="{end}"' in html
    assert "Clear" in html

    assert "Metro card recharge" in html
    assert "Monthly broadband bill" in html
    assert "Pharmacy vitamins and checkup" in html
    assert "Morning coffee and breakfast" not in html
    assert "Running shoes" not in html

    # Category breakdown reflects only the 3 filtered items
    assert "66.1%" in html  # 1499 / 2269
    assert "28.6%" in html  # 650 / 2269
    assert "5.3%" in html   # 120 / 2269
    assert "Shopping" not in html
    assert "Entertainment" not in html


def test_filter_start_date_only_and_end_date_only(client):
    _sign_in_demo(client)
    today = date.today()

    # start_date only: days 22, 26 -> Other 320.00 + Food 185.00 = 505.00
    start_only = today.replace(day=22).isoformat()
    start_html = client.get(f"/expenses?start_date={start_only}").get_data(as_text=True)
    assert "2 entries (filtered)" in start_html
    assert "₹505.00" in start_html
    assert "Stationery and notebook" in start_html
    assert "Dinner takeout" in start_html
    assert "Running shoes" not in start_html

    # end_date only: days 1, 4 -> Food 245.50 + Transport 120.00 = 365.50
    end_only = today.replace(day=4).isoformat()
    end_html = client.get(f"/expenses?end_date={end_only}").get_data(as_text=True)
    assert "2 entries (filtered)" in end_html
    assert "₹365.50" in end_html
    assert "Morning coffee and breakfast" in end_html
    assert "Metro card recharge" in end_html
    assert "Monthly broadband bill" not in end_html


def test_quick_presets_filter_across_months_and_update_this_month_card(client):
    _sign_in_demo(client)
    today = date.today()
    prev_month_end = today.replace(day=1) - timedelta(days=1)
    prev_month_start = prev_month_end.replace(day=1)
    prev_month_sample = prev_month_end.replace(day=15).isoformat()

    conn = db.get_db()
    try:
        conn.execute(
            """
            INSERT INTO expenses (user_id, amount, category, date, description)
            VALUES (?, ?, ?, ?, ?)
            """,
            (1, 800.00, "Food", prev_month_sample, "Last month groceries"),
        )
        conn.commit()
    finally:
        conn.close()

    # Unfiltered shows all 9 entries (4769.25 + 800.00 = 5569.25), while This month card stays 4769.25
    all_html = client.get("/expenses").get_data(as_text=True)
    assert "9 entries" in all_html
    assert "₹5,569.25" in all_html
    assert "₹4,769.25" in all_html
    assert "Last month groceries" in all_html

    # Last month preset filters to only the 800.00 entry and sets This month stat to ₹0.00
    last_month_html = client.get(
        f"/expenses?start_date={prev_month_start.isoformat()}&end_date={prev_month_end.isoformat()}"
    ).get_data(as_text=True)
    assert "1 entry (filtered)" in last_month_html
    assert "₹800.00" in last_month_html
    assert "₹0.00" in last_month_html
    assert "Last month groceries" in last_month_html
    assert "Monthly broadband bill" not in last_month_html
    assert "100.0%" in last_month_html
    assert 'aria-current="true"' in last_month_html

    # This month preset shows only the 8 current-month entries
    month_last_day = calendar.monthrange(today.year, today.month)[1]
    this_month_start = today.replace(day=1).isoformat()
    this_month_end = today.replace(day=month_last_day).isoformat()
    this_month_html = client.get(
        f"/expenses?start_date={this_month_start}&end_date={this_month_end}"
    ).get_data(as_text=True)
    assert "8 entries (filtered)" in this_month_html
    assert "₹4,769.25" in this_month_html
    assert "Last month groceries" not in this_month_html


def test_filter_enforces_user_isolation(client):
    _register_and_login(client)
    today = date.today()
    start = today.replace(day=1).isoformat()
    end = today.replace(day=26).isoformat()

    # Add a single expense for the new user inside the same month as demo user's 8 expenses
    client.post(
        "/expenses/add",
        data={
            "amount": "99.00",
            "category": "Other",
            "date": today.replace(day=12).isoformat(),
            "description": "Riya notebook",
        },
    )

    html = client.get(f"/expenses?start_date={start}&end_date={end}").get_data(as_text=True)
    assert "1 entry (filtered)" in html
    assert "₹99.00" in html
    assert "Riya notebook" in html
    assert "Monthly broadband bill" not in html
    assert "₹4,769.25" not in html


def test_filtered_empty_state_shows_zero_stats_and_clear_link(client):
    _sign_in_demo(client)

    res = client.get("/expenses?start_date=2020-01-01&end_date=2020-01-31")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    assert "0 entries (filtered)" in html
    assert ">0<" in html
    assert "₹0.00" in html
    assert "No expenses match this date range" in html
    assert "Clear filter" in html
    assert "No expenses recorded yet" not in html


@pytest.mark.parametrize(
    ("query", "expected_error"),
    [
        ("start_date=2026-02-30", "Please enter valid dates in YYYY-MM-DD format."),
        ("end_date=not-a-date", "Please enter valid dates in YYYY-MM-DD format."),
        ("start_date=2026-1-5", "Please enter valid dates in YYYY-MM-DD format."),
        ("start_date=2026-12-20&end_date=2026-12-01", "Start date cannot be after end date."),
    ],
)
def test_invalid_date_filter_shows_error_and_falls_back_safely(client, query, expected_error):
    _sign_in_demo(client)

    res = client.get(f"/expenses?{query}")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    assert expected_error in html
    # Falls back to showing unfiltered ledger entries
    assert "8 entries" in html
    assert "₹4,769.25" in html
    assert "Monthly broadband bill" in html
