import hashlib
from datetime import datetime, timedelta

from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import EMAIL, ORIGIN, PASSWORD


def test_login_sets_cookie_and_stores_only_digests(client, register, login, db) -> None:
    register()
    response = login()
    assert response.status_code == 200
    body = response.json()
    assert body["user"]["email"] == EMAIL
    assert "password_hash" not in response.text

    cookie_header = response.headers["set-cookie"].lower()
    assert "httponly" in cookie_header
    assert "samesite=lax" in cookie_header
    assert "max-age=28800" in cookie_header
    assert "secure" not in cookie_header  # plain HTTP

    token = response.cookies["session"]
    session = db.sessions.find_one()
    assert session["token_hash"] == hashlib.sha256(token.encode()).hexdigest()
    assert session["csrf_token_hash"] == hashlib.sha256(body["csrf_token"].encode()).hexdigest()
    assert token not in str(session)
    assert body["csrf_token"] not in str(session)
    assert session["expires_at"] - session["created_at"] == timedelta(hours=8)
    assert datetime.fromisoformat(body["expires_at"]) == session["expires_at"]


def test_cookie_is_secure_on_https(register, db) -> None:
    register()
    https = TestClient(app, base_url="https://testserver", headers={"Origin": ORIGIN})
    response = https.post("/api/v1/auth/login", json={"email": EMAIL, "password": PASSWORD})
    assert "secure" in response.headers["set-cookie"].lower()


def test_unknown_email_and_wrong_password_look_the_same(register, login) -> None:
    register()
    wrong = login(password="wrong-password-123")
    unknown = login(email="nobody@example.test")
    assert wrong.status_code == unknown.status_code == 401
    for response in (wrong, unknown):
        error = response.json()["error"]
        assert error["code"] == "INVALID_CREDENTIALS"
        assert "set-cookie" not in response.headers
    assert wrong.json()["error"]["message"] == unknown.json()["error"]["message"]


def test_inactive_account_cannot_log_in(register, login, db) -> None:
    register()
    db.users.update_one({}, {"$set": {"status": "INACTIVE"}})
    response = login()
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_INACTIVE"
    assert db.sessions.count_documents({}) == 0


def test_sixth_attempt_after_five_failures_is_429(register, login) -> None:
    register()
    for _ in range(5):
        assert login(password="wrong-password-123").status_code == 401
    response = login()  # even the right password now waits
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"
    assert 0 < int(response.headers["Retry-After"]) <= 900
    assert login(email="other@example.test").status_code == 401  # other accounts unaffected


def test_successful_login_resets_the_failure_count(register, login) -> None:
    register()
    for _ in range(2):
        for _ in range(4):
            assert login(password="wrong-password-123").status_code == 401
        assert login().status_code == 200


def test_client_cannot_send_extra_fields(client, db) -> None:
    body = {"email": EMAIL, "password": PASSWORD, "role": "ADMIN"}
    assert client.post("/api/v1/auth/login", json=body).status_code == 422
