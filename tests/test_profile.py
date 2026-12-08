import os
import sys

import pytest
from werkzeug.security import check_password_hash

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


def test_profile_requires_login_on_get_and_post(client):
    get_res = client.get("/profile", follow_redirects=False)
    assert get_res.status_code == 302
    assert get_res.headers["Location"].endswith("/login")

    post_res = client.post(
        "/profile",
        data={"action": "update_name", "name": "Hacker"},
        follow_redirects=False,
    )
    assert post_res.status_code == 302
    assert post_res.headers["Location"].endswith("/login")

    login_html = client.get("/login").get_data(as_text=True)
    assert "Please sign in to continue." in login_html


def test_profile_renders_demo_user_details_and_summary(client):
    _sign_in_demo(client)

    res = client.get("/profile")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    assert "Demo User" in html
    assert "demo@spendly.com" in html
    assert ">DU<" in html
    assert "Member since" in html
    assert ">8<" in html
    assert "₹4,769.25" in html
    assert 'aria-current="page"' in html
    assert "static/css/profile.css" in html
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


def test_profile_renders_zero_summary_for_new_user(client):
    client.post(
        "/register",
        data={
            "name": "Aarav Mehta",
            "email": "aarav@example.com",
            "password": "securepassword1",
        },
    )
    client.post(
        "/login",
        data={"email": "aarav@example.com", "password": "securepassword1"},
    )

    res = client.get("/profile")
    assert res.status_code == 200
    html = res.get_data(as_text=True)

    assert "Aarav Mehta" in html
    assert "aarav@example.com" in html
    assert ">AM<" in html
    assert ">0<" in html
    assert "₹0.00" in html
    assert "Expenses by category" in html
    assert "No expenses recorded yet." in html
    assert "₹1,499.00" not in html


def test_profile_update_name_success_syncs_db_and_session(client):
    _sign_in_demo(client)

    res = client.post(
        "/profile",
        data={"action": "update_name", "name": "  Rohan Sharma  "},
        follow_redirects=False,
    )
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/profile")

    with client.session_transaction() as sess:
        assert sess["user_name"] == "Rohan Sharma"

    conn = db.get_db()
    try:
        user = conn.execute("SELECT name FROM users WHERE id = 1").fetchone()
        assert user["name"] == "Rohan Sharma"
    finally:
        conn.close()

    profile_html = client.get("/profile").get_data(as_text=True)
    assert "Profile name updated." in profile_html
    assert "Rohan Sharma" in profile_html
    assert ">RS<" in profile_html


def test_profile_update_name_blank_rejected(client):
    _sign_in_demo(client)

    res = client.post(
        "/profile",
        data={"action": "update_name", "name": "   "},
    )
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert "Full name is required." in html

    conn = db.get_db()
    try:
        user = conn.execute("SELECT name FROM users WHERE id = 1").fetchone()
        assert user["name"] == "Demo User"
    finally:
        conn.close()


def test_profile_change_password_success_updates_hash_and_login(client):
    _sign_in_demo(client)

    res = client.post(
        "/profile",
        data={
            "action": "change_password",
            "current_password": "demo123",
            "new_password": "newstrongpassword9",
            "confirm_password": "newstrongpassword9",
        },
        follow_redirects=False,
    )
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/profile")

    profile_html = client.get("/profile").get_data(as_text=True)
    assert "Password updated successfully." in profile_html

    conn = db.get_db()
    try:
        user = conn.execute("SELECT password_hash FROM users WHERE id = 1").fetchone()
        assert check_password_hash(user["password_hash"], "newstrongpassword9")
        assert not check_password_hash(user["password_hash"], "demo123")
    finally:
        conn.close()

    client.get("/logout")
    old_login = client.post(
        "/login",
        data={"email": "demo@spendly.com", "password": "demo123"},
        follow_redirects=False,
    )
    assert old_login.status_code == 200
    assert "Invalid email or password." in old_login.get_data(as_text=True)

    new_login = client.post(
        "/login",
        data={"email": "demo@spendly.com", "password": "newstrongpassword9"},
        follow_redirects=False,
    )
    assert new_login.status_code == 302
    assert new_login.headers["Location"].endswith("/")


@pytest.mark.parametrize(
    ("current_password", "new_password", "confirm_password", "expected_error"),
    [
        ("", "newstrong9", "newstrong9", "All password fields are required."),
        ("wrongpass", "newstrong9", "newstrong9", "Current password is incorrect."),
        ("demo123", "short", "short", "New password must be at least 8 characters long."),
        ("demo123", "newstrong9", "different9", "New passwords do not match."),
    ],
)
def test_profile_change_password_validation_errors(
    client, current_password, new_password, confirm_password, expected_error
):
    _sign_in_demo(client)

    res = client.post(
        "/profile",
        data={
            "action": "change_password",
            "current_password": current_password,
            "new_password": new_password,
            "confirm_password": confirm_password,
        },
    )
    assert res.status_code == 200
    html = res.get_data(as_text=True)
    assert expected_error in html
    if new_password:
        assert new_password not in html
    if confirm_password:
        assert confirm_password not in html

    conn = db.get_db()
    try:
        user = conn.execute("SELECT password_hash FROM users WHERE id = 1").fetchone()
        assert check_password_hash(user["password_hash"], "demo123")
    finally:
        conn.close()


def test_profile_clears_stale_session_when_user_missing(client):
    with client.session_transaction() as sess:
        sess["user_id"] = 9999
        sess["user_name"] = "Ghost User"

    res = client.get("/profile", follow_redirects=False)
    assert res.status_code == 302
    assert res.headers["Location"].endswith("/login")

    with client.session_transaction() as sess:
        assert "user_id" not in sess
        assert "user_name" not in sess
