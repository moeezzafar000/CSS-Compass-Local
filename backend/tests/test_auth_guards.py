from datetime import timedelta

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.api.deps import AdminUser, ReviewerUser, StudentUser
from app.errors import install_error_handlers
from app.services.clock import utc_now

probe = FastAPI()
install_error_handlers(probe)


@probe.get("/student")
def student_only(auth: StudentUser) -> str:
    return "ok"


@probe.get("/admin")
def admin_only(auth: AdminUser) -> str:
    return "ok"


@probe.get("/reviewer")
def reviewer_only(auth: ReviewerUser) -> str:
    return "ok"


@pytest.mark.parametrize(
    ("role", "reviewer", "expected"),
    [
        ("STUDENT", False, {"student": 200, "admin": 403, "reviewer": 403}),
        ("ADMIN", False, {"student": 403, "admin": 200, "reviewer": 403}),
        ("ADMIN", True, {"student": 403, "admin": 200, "reviewer": 200}),
    ],
)
def test_role_guards(client, signed_in, db, role, reviewer, expected) -> None:
    db.users.update_one({}, {"$set": {"role": role, "reviewer_capability": reviewer}})
    guarded = TestClient(probe, cookies={"session": client.cookies["session"]})
    assert {path: guarded.get(f"/{path}").status_code for path in expected} == expected


@pytest.mark.parametrize(
    "stale",
    [
        {"last_seen": timedelta(minutes=31)},
        {"expires_at": timedelta(seconds=1)},
    ],
    ids=["idle", "absolute"],
)
def test_expired_session_is_401(client, signed_in, db, stale) -> None:
    db.sessions.update_one({}, {"$set": {k: utc_now() - age for k, age in stale.items()}})
    response = client.get("/api/v1/me")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "SESSION_EXPIRED"


def test_activity_refreshes_last_seen(client, signed_in, db) -> None:
    old = utc_now() - timedelta(minutes=20)
    db.sessions.update_one({}, {"$set": {"last_seen": old}})
    assert client.get("/api/v1/me").status_code == 200
    assert db.sessions.find_one()["last_seen"] > old


def test_deactivation_takes_effect_on_the_next_request(client, signed_in, db) -> None:
    db.users.update_one({}, {"$set": {"status": "INACTIVE"}})
    response = client.get("/api/v1/me")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_INACTIVE"
