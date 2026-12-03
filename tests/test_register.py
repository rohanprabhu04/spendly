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


def _count_users():
    conn = db.get_db()
    try:
        return conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    finally:
        conn.close()


def test_get_register_renders_form(client):
    response = client.get("/register")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Create your account" in html
    assert 'name="name"' in html
    assert 'name="email"' in html
    assert 'name="password"' in html


def test_register_success_creates_user_with_hashed_password(client):
    response = client.post(
        "/register",
        data={
            "name": "  Asha Rao  ",
            "email": "  Asha@Example.com ",
            "password": "securepassword123",
        },
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")

    conn = db.get_db()
    try:
        user = conn.execute(
            "SELECT name, email, password_hash FROM users WHERE email = ?",
            ("asha@example.com",),
        ).fetchone()
    finally:
        conn.close()

    assert user is not None
    assert user["name"] == "Asha Rao"
    assert user["email"] == "asha@example.com"
    assert user["password_hash"] != "securepassword123"
    assert check_password_hash(user["password_hash"], "securepassword123")

    redirect_response = client.get("/login")
    assert redirect_response.status_code == 200
    assert "Account created successfully. Please sign in." in redirect_response.get_data(
        as_text=True
    )


@pytest.mark.parametrize("duplicate_email", ["demo@spendly.com", "DEMO@SPENDLY.COM"])
def test_register_duplicate_email_rejected(client, duplicate_email):
    initial_count = _count_users()
    response = client.post(
        "/register",
        data={
            "name": "Another User",
            "email": duplicate_email,
            "password": "securepassword123",
        },
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "An account with this email already exists." in html
    assert 'value="Another User"' in html
    assert _count_users() == initial_count


@pytest.mark.parametrize(
    ("name", "email", "password", "expected_error"),
    [
        ("   ", "valid@example.com", "securepassword123", "Full name is required."),
        ("Asha", "", "securepassword123", "Email address is required."),
        ("Asha", "invalid-email", "securepassword123", "Please enter a valid email address."),
        ("Asha", "valid@example.com", "short77", "Password must be at least 8 characters long."),
    ],
)
def test_register_validation_errors(client, name, email, password, expected_error):
    initial_count = _count_users()
    response = client.post(
        "/register",
        data={"name": name, "email": email, "password": password},
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert expected_error in html
    assert password not in html
    assert _count_users() == initial_count
