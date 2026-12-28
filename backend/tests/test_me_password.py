"""API-55 POST /me/password: change password (M01)."""

import pytest

from app.repositories import users
from app.services import passwords
from app.services.clock import utc_now
from tests.conftest import PASSWORD

URL = "/api/v1/me/password"
NEW = "a-brand-new-password-42"
BODY = {"current_password": PASSWORD, "new_password": NEW}


def change(client, headers, body=BODY):
    return client.post(URL, json=body, headers=headers)


def test_change_password_returns_a_fresh_session(client, signed_in, login, db) -> None:
    old_token = client.cookies["session"]
    other = login()
    other_token = client.cookies["session"]
    headers = {"X-CSRF-Token": other.json()["csrf_token"]}

    response = change(client, headers)
    assert response.status_code == 200
    body = response.json()
    assert set(body) == {"user", "csrf_token", "expires_at"}
    assert "password_hash" not in body["user"]
    new_token = client.cookies["session"]
    assert new_token not in (old_token, other_token)

    # Every earlier session is revoked; only the new one is live, and it works.
    live = list(db.sessions.find({"revoked_at": None}))
    assert len(live) == 1
    assert db.sessions.count_documents({}) == 3
    assert client.get("/api/v1/me").status_code == 200
    # The new CSRF token works for writes.
    fresh = {"X-CSRF-Token": body["csrf_token"]}
    assert client.patch("/api/v1/me", json={"name": "Renamed"}, headers=fresh).status_code == 200


def test_change_password_updates_the_hash_and_login(client, signed_in, login, db) -> None:
    assert change(client, signed_in).status_code == 200
    stored = db.users.find_one()["password_hash"]
    assert stored.startswith("$argon2id$")
    assert passwords.verify_password(NEW, stored)[0]
    assert login().status_code == 401
    assert login(password=NEW).status_code == 200


def test_change_password_writes_an_audit_event(client, signed_in, db) -> None:
    assert change(client, signed_in).status_code == 200
    event = db.audit_events.find_one()
    user_id = db.users.find_one()["_id"]
    assert event["action"] == "PASSWORD_CHANGED"
    assert event["actor_id"] == user_id
    assert event["entity_id"] == user_id
    assert PASSWORD not in str(event) and NEW not in str(event)


def test_change_password_wrong_current_changes_nothing(client, signed_in, db) -> None:
    before = db.users.find_one()["password_hash"]
    response = change(client, signed_in, {**BODY, "current_password": "not-my-password-1"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CURRENT_PASSWORD_INCORRECT"
    assert db.users.find_one()["password_hash"] == before
    assert db.sessions.count_documents({"revoked_at": None}) == 1
    assert db.audit_events.count_documents({}) == 0


def test_change_password_wrong_guesses_are_rate_limited(client, signed_in, db) -> None:
    wrong = {**BODY, "current_password": "not-my-password-1"}
    for _ in range(5):
        assert change(client, signed_in, wrong).status_code == 403
    response = change(client, signed_in)
    assert response.status_code == 429
    assert response.json()["error"]["code"] == "RATE_LIMITED"
    assert int(response.headers["Retry-After"]) > 0


@pytest.mark.parametrize(
    "body",
    [
        {"current_password": PASSWORD, "new_password": "short"},
        {"current_password": PASSWORD, "new_password": "x" * 129},
        {"current_password": PASSWORD, "new_password": PASSWORD},
        {"current_password": "", "new_password": NEW},
        {"new_password": NEW},
        {**BODY, "role": "ADMIN"},
    ],
)
def test_change_password_validates_the_body(client, signed_in, db, body) -> None:
    response = change(client, signed_in, body)
    assert response.status_code == 422
    assert db.sessions.count_documents({"revoked_at": None}) == 1


def test_change_password_needs_csrf(client, signed_in, db) -> None:
    response = change(client, {})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_change_password_without_a_session_is_401(client) -> None:
    assert change(client, {}).status_code == 401


def test_change_password_blocks_inactive_accounts(client, signed_in, db) -> None:
    db.users.update_one({}, {"$set": {"status": "INACTIVE"}})
    response = change(client, signed_in)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_change_password_conflict_when_hash_moved(client, signed_in, db, monkeypatch) -> None:
    monkeypatch.setattr(users, "set_password_hash_if", lambda *args: None)
    response = change(client, signed_in)
    assert response.status_code == 409
    assert db.sessions.count_documents({"revoked_at": None}) == 1


def test_password_gate_lets_only_one_change_through(client, signed_in, db) -> None:
    user = db.users.find_one()
    old = user["password_hash"]
    assert users.set_password_hash_if(user["_id"], old, "first", utc_now()) is not None
    assert users.set_password_hash_if(user["_id"], old, "second", utc_now()) is None
    assert db.users.find_one()["password_hash"] == "first"
