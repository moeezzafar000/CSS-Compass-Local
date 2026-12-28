import json
from datetime import datetime, timedelta

import pytest
from pymongo.errors import ConnectionFailure

from app.repositories import consents, deletion_ledger, users
from app.services.clock import utc_now
from tests.conftest import EMAIL, PASSWORD

URL = "/api/v1/me"
BODY = {"password": PASSWORD, "confirm": "DELETE"}


def delete_me(client, headers, body=BODY):
    return client.request("DELETE", URL, json=body, headers=headers)


def assert_untouched(db) -> None:
    assert db.users.find_one()["status"] == "ACTIVE"
    assert db.deletion_ledger.count_documents({}) == 0
    assert db.sessions.count_documents({"revoked_at": None}) == db.sessions.count_documents({})


def test_delete_me_records_the_request(client, signed_in, db, ledger_copy) -> None:
    before = utc_now()
    response = delete_me(client, signed_in)
    assert response.status_code == 202
    body = response.json()
    assert set(body) == {"deletion_request_id", "state", "complete_by"}
    assert body["state"] == "REQUESTED"

    entry = db.deletion_ledger.find_one()
    # The six SRS fields plus the retry bookkeeping the purge worker needs. No personal content.
    assert set(entry) == {
        "_id",
        "user_id",
        "requested_at",
        "completed_at",
        "backup_expiry_at",
        "state",
        "retry_count",
        "next_retry_at",
        "lease_until",
    }
    assert str(entry["_id"]) == body["deletion_request_id"]
    assert entry["state"] == "REQUESTED"
    assert entry["completed_at"] is None
    assert before <= entry["requested_at"] <= utc_now()
    complete_by = datetime.fromisoformat(body["complete_by"])
    # BR-13 / FR-077: seven days, not thirty.
    assert complete_by == entry["requested_at"] + timedelta(days=7)
    # Set only when the purge is done, so the TTL can never drop a request that is still open.
    assert entry["backup_expiry_at"] is None
    assert entry["retry_count"] == 0
    assert entry["next_retry_at"] == entry["requested_at"]
    assert entry["lease_until"] is None

    assert db.users.find_one()["status"] == "PENDING_DELETION"
    event = db.audit_events.find_one()
    assert event["action"] == "ACCOUNT_DELETION_REQUESTED"
    assert event["entity_id"] == entry["_id"]

    # The off-database copy holds one line with ids and a time only.
    lines = ledger_copy.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    line = json.loads(lines[0])
    assert set(line) == {"v", "event", "request_id", "user_id", "at"}
    assert line["event"] == "REQUESTED"
    assert line["request_id"] == body["deletion_request_id"]
    assert line["user_id"] == str(entry["user_id"])


def test_delete_me_keeps_the_account_if_the_ledger_copy_fails(
    client, signed_in, db, monkeypatch
) -> None:
    from app.repositories import deletion_ledger_copy  # new in A1.3

    def _disk_full(entry):
        raise OSError("disk full")

    monkeypatch.setattr(deletion_ledger_copy, "append", _disk_full)
    response = delete_me(client, signed_in)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DEPENDENCY_UNAVAILABLE"
    assert_untouched(db)


def test_delete_me_revokes_every_session_and_blocks_sign_in(client, signed_in, login, db) -> None:
    first_token = client.cookies["session"]
    second = login()
    headers = {"X-CSRF-Token": second.json()["csrf_token"]}

    response = delete_me(client, headers)
    assert response.status_code == 202
    assert 'session=""' in response.headers["set-cookie"]
    assert db.sessions.count_documents({}) == 2
    assert db.sessions.count_documents({"revoked_at": None}) == 0

    client.cookies.set("session", first_token)
    assert client.get(URL).status_code == 401
    again = login()
    assert again.status_code == 403
    assert again.json()["error"]["code"] == "ACCOUNT_INACTIVE"


def test_delete_me_leaves_other_users_alone(client, register, login, signed_in, db) -> None:
    other = "student2@example.test"
    register(email=other)
    login(email=other)
    other_id = db.users.find_one({"email_normalized": other})["_id"]
    consents.insert({"user_id": other_id, "purpose": "RESEARCH", "withdrawn_at": None})
    headers = {"X-CSRF-Token": login(email=EMAIL).json()["csrf_token"]}

    assert delete_me(client, headers).status_code == 202
    assert db.users.find_one({"_id": other_id})["status"] == "ACTIVE"
    assert db.sessions.count_documents({"user_id": other_id, "revoked_at": None}) == 1
    assert consents.find_by_user(other_id)[0]["withdrawn_at"] is None


def test_delete_me_withdraws_consents(client, signed_in, db) -> None:
    user_id = db.users.find_one()["_id"]
    earlier = utc_now() - timedelta(days=3)
    for purpose, withdrawn_at in (("RESEARCH", None), ("REMOTE_GENERATION", earlier)):
        consents.insert(
            {
                "user_id": user_id,
                "purpose": purpose,
                "policy_version": "test-1",
                "decision": True,
                "at": earlier,
                "withdrawn_at": withdrawn_at,
            }
        )
    assert delete_me(client, signed_in).status_code == 202
    stored = {c["purpose"]: c["withdrawn_at"] for c in consents.find_by_user(user_id)}
    assert stored["RESEARCH"] > earlier
    assert stored["REMOTE_GENERATION"] == earlier


def test_delete_me_with_a_wrong_password_changes_nothing(client, signed_in, db) -> None:
    response = delete_me(client, signed_in, {**BODY, "password": "wrong-password-here"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "RECENT_LOGIN_REQUIRED"
    assert_untouched(db)


def test_delete_me_wrong_passwords_are_rate_limited(client, signed_in, db) -> None:
    wrong = {**BODY, "password": "wrong-password-here"}
    for _ in range(5):
        assert delete_me(client, signed_in, wrong).status_code == 403
    response = delete_me(client, signed_in)
    assert response.status_code == 429
    assert response.headers["Retry-After"]
    assert_untouched(db)


def test_delete_me_needs_a_recent_login(client, signed_in, login, db) -> None:
    db.sessions.update_one({}, {"$set": {"created_at": utc_now() - timedelta(minutes=16)}})
    for _ in range(6):
        response = delete_me(client, signed_in)
        assert response.status_code == 403
        assert response.json()["error"]["code"] == "RECENT_LOGIN_REQUIRED"
    assert_untouched(db)
    # Stale attempts do not use up the login budget.
    headers = {"X-CSRF-Token": login().json()["csrf_token"]}
    assert delete_me(client, headers).status_code == 202


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"password": PASSWORD},
        {"confirm": "DELETE"},
        {"password": PASSWORD, "confirm": "delete"},
        {**BODY, "status": "INACTIVE"},
        {**BODY, "user_id": "0" * 24},
    ],
)
def test_delete_me_validates_the_body(client, signed_in, db, body) -> None:
    response = delete_me(client, signed_in, body)
    assert response.status_code == 422
    assert response.json()["error"]["fields"]
    assert_untouched(db)


def test_delete_me_needs_csrf(client, signed_in, db) -> None:
    response = delete_me(client, {})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"
    assert_untouched(db)


def test_delete_me_without_a_session_is_401(client) -> None:
    assert delete_me(client, {}).status_code == 401


def test_delete_me_keeps_the_account_if_the_ledger_fails(
    client, signed_in, db, monkeypatch
) -> None:
    def _down(document):
        raise ConnectionFailure("down")

    monkeypatch.setattr(deletion_ledger, "insert", _down)
    response = delete_me(client, signed_in)
    assert response.status_code == 503
    assert_untouched(db)


def test_status_gate_lets_only_one_request_through(client, signed_in, db) -> None:
    user_id = db.users.find_one()["_id"]
    assert users.set_status_if(user_id, "ACTIVE", "PENDING_DELETION", utc_now()) is not None
    assert users.set_status_if(user_id, "ACTIVE", "PENDING_DELETION", utc_now()) is None


def test_deletion_collections_have_their_indexes(db) -> None:
    ledger = db.deletion_ledger.index_information()
    assert ledger["user_id_1"]["key"] == [("user_id", 1)]
    assert ledger["backup_expiry_at_1"]["expireAfterSeconds"] == 0
    assert db.consents.index_information()["user_id_1_purpose_1"]["key"] == [
        ("user_id", 1),
        ("purpose", 1),
    ]
