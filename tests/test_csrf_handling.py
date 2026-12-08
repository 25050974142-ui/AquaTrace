import pytest

from app import create_app, db


@pytest.fixture
def client():
    app = create_app(
        {
            "TESTING": True,
            "SECRET_KEY": "csrf-handler-test-secret",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
        }
    )
    with app.app_context():
        db.create_all()
    with app.test_client() as test_client:
        yield test_client
    with app.app_context():
        db.session.remove()
        db.engine.dispose()


def test_csrf_error_flashes_message_and_returns_to_same_origin_referrer(client):
    response = client.post(
        "/login",
        headers={"Referer": "http://localhost/login"},
        follow_redirects=True,
    )

    assert response.status_code == 200
    assert b"Sesi formulir kedaluwarsa, silakan coba lagi." in response.data


def test_csrf_error_does_not_redirect_to_external_referrer(client):
    response = client.post(
        "/login",
        headers={"Referer": "https://example.invalid/phishing"},
        follow_redirects=False,
    )

    assert response.status_code == 302
    assert response.headers["Location"] == "/"


def test_logout_csrf_error_clears_session_and_shows_expired_message(client):
    with client.session_transaction() as session:
        session["user_id"] = 123
        session["custom_session_value"] = "stale"

    response = client.post("/logout", follow_redirects=True)

    assert response.status_code == 200
    assert b"Sesi Anda telah berakhir." in response.data
    with client.session_transaction() as session:
        assert "user_id" not in session
        assert "custom_session_value" not in session
