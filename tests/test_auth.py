import os
import sys

import pytest
from flask import get_flashed_messages, session

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import database.db as db
from app import app, login_required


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


def test_get_login_renders_form(client):
    response = client.get("/login")
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Welcome back" in html
    assert 'name="email"' in html
    assert 'name="password"' in html


def test_login_demo_user_success_and_navbar_state(client):
    response = client.post(
        "/login",
        data={"email": "demo@spendly.com", "password": "demo123"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")

    with client.session_transaction() as sess:
        assert sess["user_id"] == 1
        assert sess["user_name"] == "Demo User"

    home_html = client.get("/").get_data(as_text=True)
    assert "Demo User" in home_html
    assert 'href="/profile"' in home_html
    assert 'href="/logout"' in home_html
    assert "Sign out" in home_html
    assert "Sign in" not in home_html
    assert "Get started" not in home_html


def test_login_normalizes_email_whitespace_and_case(client):
    response = client.post(
        "/login",
        data={"email": "  DEMO@SPENDLY.COM  ", "password": "demo123"},
        follow_redirects=False,
    )
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/")

    with client.session_transaction() as sess:
        assert sess["user_id"] == 1
        assert sess["user_name"] == "Demo User"


def test_login_newly_registered_user_success(client):
    register_response = client.post(
        "/register",
        data={
            "name": "Meera Nair",
            "email": "meera@example.com",
            "password": "strongpassword99",
        },
        follow_redirects=False,
    )
    assert register_response.status_code == 302

    login_response = client.post(
        "/login",
        data={"email": "meera@example.com", "password": "strongpassword99"},
        follow_redirects=True,
    )
    assert login_response.status_code == 200
    html = login_response.get_data(as_text=True)
    assert "Meera Nair" in html
    assert "Sign out" in html


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("demo@spendly.com", "wrong-password"),
        ("unknown@spendly.com", "demo123"),
    ],
)
def test_login_invalid_credentials_rejected(client, email, password):
    response = client.post(
        "/login",
        data={"email": email, "password": password},
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Invalid email or password." in html
    assert f'value="{email}"' in html
    assert password not in html

    with client.session_transaction() as sess:
        assert "user_id" not in sess


@pytest.mark.parametrize(
    ("email", "password"),
    [
        ("   ", "demo123"),
        ("demo@spendly.com", ""),
    ],
)
def test_login_empty_fields_rejected(client, email, password):
    response = client.post(
        "/login",
        data={"email": email, "password": password},
    )
    assert response.status_code == 200
    html = response.get_data(as_text=True)
    assert "Email address and password are required." in html

    with client.session_transaction() as sess:
        assert "user_id" not in sess


def test_authenticated_user_redirected_from_login_and_register(client):
    client.post(
        "/login",
        data={"email": "demo@spendly.com", "password": "demo123"},
    )

    for path in ("/login", "/register"):
        response = client.get(path, follow_redirects=False)
        assert response.status_code == 302
        assert response.headers["Location"].endswith("/")


def test_logout_clears_session_and_redirects(client):
    client.post(
        "/login",
        data={"email": "demo@spendly.com", "password": "demo123"},
    )

    logout_response = client.get("/logout", follow_redirects=False)
    assert logout_response.status_code == 302
    assert logout_response.headers["Location"].endswith("/login")

    with client.session_transaction() as sess:
        assert "user_id" not in sess
        assert "user_name" not in sess

    login_html = client.get("/login").get_data(as_text=True)
    assert "You have been signed out." in login_html

    home_html = client.get("/").get_data(as_text=True)
    assert "Sign in" in home_html
    assert "Get started" in home_html
    assert "Sign out" not in home_html


def test_logout_when_unauthenticated_redirects_to_login(client):
    response = client.get("/logout", follow_redirects=False)
    assert response.status_code == 302
    assert response.headers["Location"].endswith("/login")


def test_login_required_decorator(client):
    protected = login_required(lambda: "protected-content")

    with app.test_request_context("/protected"):
        redirect_response = protected()
        assert redirect_response.status_code == 302
        assert redirect_response.headers["Location"].endswith("/login")
        flashed = get_flashed_messages(with_categories=True)
        assert ("error", "Please sign in to continue.") in flashed

    with app.test_request_context("/protected"):
        session["user_id"] = 1
        assert protected() == "protected-content"
