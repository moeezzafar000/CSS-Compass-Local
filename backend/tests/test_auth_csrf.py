from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import EMAIL, ORIGIN, PASSWORD

URL = "/api/v1/auth/csrf"
LOGOUT = "/api/v1/auth/logout"


def test_reload_gets_a_working_token(client, signed_in) -> None:
    # A page reload loses the login token; the new one must work for state changes.
    response = client.get(URL)
    assert response.status_code == 200
    assert response.headers["cache-control"] == "no-store"
    token = response.json()["csrf_token"]
    assert token and token != signed_in["X-CSRF-Token"]
    assert client.post(LOGOUT, headers={"X-CSRF-Token": token}).status_code == 204


def test_the_old_token_stops_working(client, signed_in) -> None:
    client.get(URL)
    response = client.post(LOGOUT, headers=signed_in)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_only_the_digest_is_stored(client, signed_in, db) -> None:
    token = client.get(URL).json()["csrf_token"]
    stored = db.sessions.find_one()
    assert token not in stored.values()
    assert stored["csrf_token_hash"] != token


def test_other_sessions_keep_their_token(client, signed_in) -> None:
    # A second browser signed in to the same account keeps its own token.
    other = TestClient(app, headers={"Origin": ORIGIN})
    body = {"email": EMAIL, "password": PASSWORD}
    other_token = other.post("/api/v1/auth/login", json=body).json()["csrf_token"]
    assert client.get(URL).status_code == 200  # rotates only the first session
    assert other.post(LOGOUT, headers={"X-CSRF-Token": other_token}).status_code == 204


def test_needs_a_session(client) -> None:
    response = client.get(URL)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_revoked_session_gets_no_token(client, signed_in) -> None:
    token = client.cookies["session"]
    client.post(LOGOUT, headers=signed_in)
    client.cookies.set("session", token)
    assert client.get(URL).status_code == 401


def test_rejects_a_foreign_origin(client, signed_in, db) -> None:
    before = db.sessions.find_one()["csrf_token_hash"]
    response = client.get(URL, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"
    assert db.sessions.find_one()["csrf_token_hash"] == before
