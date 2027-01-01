import os
import sys
from datetime import date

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


def test_expense_routes_require_login(client):
    for method, path in [
        ("GET", "/expenses"),
        ("GET", "/expenses/add"),
        ("POST", "/expenses/add"),
        ("GET", "/expenses/1/edit"),
        ("POST", "/expenses/1/edit"),
        ("POST", "/expenses/1/delete"),
    ]:
        res = client.open(path, method=method, follow_redirects=False)
        assert res.status_code == 302
        assert res.headers["Location"].endswith("/login")

    login_html = client.get("/login").get_data(as_text=True)
    assert "Please sign in to continue." in login_html


def test_expenses_list_renders_seeded_demo_entries(client):
    _sign_in_demo(client)

    res = client.get("/expenses")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    assert "static/css/expenses.css" in html
    assert 'aria-current="page"' in html
    assert "8 entries" in html
    assert ">8<" in html
    assert "₹4,769.25" in html
    assert "Monthly broadband bill" in html
    assert "Running shoes" in html
    assert "Expenses by category" in html

    expected_categories = [
        ("Bills", "1 entry", "₹1,499.00", "31.4%"),
        ("Shopping", "1 entry", "₹1,250.75", "26.2%"),
        ("Health", "1 entry", "₹650.00", "13.6%"),
        ("Entertainment", "1 entry", "₹499.00", "10.5%"),
        ("Food", "2 entries", "₹430.50", "9.0%"),
        ("Other", "1 entry", "₹320.00", "6.7%"),
        ("Transport", "1 entry", "₹120.00", "2.5%"),
    ]
    positions = []
    for category, count_label, amount_str, share_str in expected_categories:
        assert category in html
        assert count_label in html
        assert amount_str in html
        assert share_str in html
        positions.append(html.index(f">{category}<"))
    assert positions == sorted(positions)


def test_expenses_list_renders_empty_state_for_new_user(client):
    _register_and_login(client)

    res = client.get("/expenses")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    assert "No expenses recorded yet" in html
    assert "0 entries" in html
    assert ">0<" in html
    assert "₹0.00" in html
    assert "Expenses by category" in html


def test_add_expense_get_and_post_success(client):
    _sign_in_demo(client)

    get_res = client.get("/expenses/add")
    assert get_res.status_code == 200
    get_html = get_res.get_data(as_text=True)
    assert "Add expense" in get_html
    assert date.today().isoformat() in get_html

    today_str = date.today().isoformat()
    post_res = client.post(
        "/expenses/add",
        data={
            "amount": "350.50",
            "category": "Food",
            "date": today_str,
            "description": "Masala dosa and filter coffee",
        },
        follow_redirects=False,
    )
    assert post_res.status_code == 302
    assert post_res.headers["Location"].endswith("/expenses")

    expenses_html = client.get("/expenses").get_data(as_text=True)
    assert "Expense added." in expenses_html
    assert "Masala dosa and filter coffee" in expenses_html
    assert "₹350.50" in expenses_html
    assert "9 entries" in expenses_html
    assert ">9<" in expenses_html
    assert "₹5,119.75" in expenses_html


@pytest.mark.parametrize(
    ("amount", "category", "date_str", "description", "expected_error"),
    [
        ("", "Food", "2026-12-01", "Lunch", "Please enter a valid positive amount."),
        ("0", "Food", "2026-12-01", "Lunch", "Please enter a valid positive amount."),
        ("-45.00", "Food", "2026-12-01", "Lunch", "Please enter a valid positive amount."),
        ("nan", "Food", "2026-12-01", "Lunch", "Please enter a valid positive amount."),
        ("inf", "Food", "2026-12-01", "Lunch", "Please enter a valid positive amount."),
        ("abc", "Food", "2026-12-01", "Lunch", "Please enter a valid positive amount."),
        ("120.00", "InvalidCat", "2026-12-01", "Lunch", "Please select a valid category."),
        ("120.00", "Food", "2026-2-1", "Lunch", "Please enter a valid date (YYYY-MM-DD)."),
        ("120.00", "Food", "2026-02-30", "Lunch", "Please enter a valid date (YYYY-MM-DD)."),
        ("120.00", "Food", "2026-12-01", "x" * 201, "Description must be 200 characters or fewer."),
    ],
)
def test_add_expense_validation_errors(client, amount, category, date_str, description, expected_error):
    _sign_in_demo(client)

    res = client.post(
        "/expenses/add",
        data={
            "amount": amount,
            "category": category,
            "date": date_str,
            "description": description,
        },
    )
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert expected_error in html

    conn = db.get_db()
    try:
        count = conn.execute("SELECT COUNT(*) FROM expenses WHERE user_id = 1").fetchone()[0]
        assert count == 8
    finally:
        conn.close()


def test_edit_expense_success_and_validation(client):
    _sign_in_demo(client)

    get_res = client.get("/expenses/1/edit")
    assert get_res.status_code == 200
    get_html = get_res.get_data(as_text=True)
    assert "Edit expense" in get_html
    assert "245.50" in get_html
    assert "Morning coffee and breakfast" in get_html

    bad_res = client.post(
        "/expenses/1/edit",
        data={
            "amount": "-10",
            "category": "Food",
            "date": date.today().isoformat(),
            "description": "Invalid update",
        },
    )
    assert bad_res.status_code == 200
    assert "Please enter a valid positive amount." in bad_res.get_data(as_text=True)

    today_str = date.today().isoformat()
    ok_res = client.post(
        "/expenses/1/edit",
        data={
            "amount": "500.00",
            "category": "Shopping",
            "date": today_str,
            "description": "Updated grocery run",
        },
        follow_redirects=False,
    )
    assert ok_res.status_code == 302
    assert ok_res.headers["Location"].endswith("/expenses")

    expenses_html = client.get("/expenses").get_data(as_text=True)
    assert "Expense updated." in expenses_html
    assert "Updated grocery run" in expenses_html
    assert "₹500.00" in expenses_html
    assert "₹5,023.75" in expenses_html


def test_delete_expense_success_and_get_rejected(client):
    _sign_in_demo(client)

    get_delete = client.get("/expenses/1/delete")
    assert get_delete.status_code == 405

    post_delete = client.post("/expenses/1/delete", follow_redirects=False)
    assert post_delete.status_code == 302
    assert post_delete.headers["Location"].endswith("/expenses")

    expenses_html = client.get("/expenses").get_data(as_text=True)
    assert "Expense deleted." in expenses_html
    assert "Morning coffee and breakfast" not in expenses_html
    assert "7 entries" in expenses_html
    assert ">7<" in expenses_html
    assert "₹4,523.75" in expenses_html


def test_expense_ownership_isolation_and_missing_ids(client):
    _register_and_login(client)

    for method, path in [
        ("GET", "/expenses/1/edit"),
        ("POST", "/expenses/1/edit"),
        ("POST", "/expenses/1/delete"),
        ("GET", "/expenses/9999/edit"),
        ("POST", "/expenses/9999/edit"),
        ("POST", "/expenses/9999/delete"),
    ]:
        res = client.open(
            path,
            method=method,
            data={"amount": "10", "category": "Food", "date": "2026-12-01", "description": "Nope"},
        )
        assert res.status_code == 404

    conn = db.get_db()
    try:
        row = conn.execute("SELECT user_id, amount FROM expenses WHERE id = 1").fetchone()
        assert row["user_id"] == 1
        assert row["amount"] == 245.50
    finally:
        conn.close()


def test_expenses_clears_stale_session_when_user_missing(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 9999
        sess["user_name"] = "Ghost User"

    res = client.get("/expenses", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/login")

    with client.session_transaction() as sess:
        assert "user_id" not in sess
        assert "user_name" not in sess
