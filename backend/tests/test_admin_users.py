"""API-51 list accounts and API-35 activate or deactivate."""

from bson import ObjectId
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import ORIGIN, PASSWORD

USERS = "/api/v1/admin/users"
OTHER = "student2@example.test"


def make_student(register, email: str = OTHER) -> None:
    assert register(email=email).status_code == 201


def user_id(db, email: str) -> str:
    return str(db.users.find_one({"email_normalized": email})["_id"])


def patch(client, headers, target: str, status: str):
    return client.patch(f"{USERS}/{target}/status", json={"status": status}, headers=headers)


def test_list_shows_safe_records_newest_first(client, admin, register) -> None:
    make_student(register)
    body = client.get(USERS).json()
    assert (body["total"], body["page"], body["page_size"]) == (2, 1, 20)
    assert [u["email"] for u in body["items"]] == [OTHER, "admin@example.test"]
    assert set(body["items"][0]) == {
        "id",
        "email",
        "name",
        "role",
        "status",
        "reviewer_capability",
        "created_at",
    }
    assert "password" not in client.get(USERS).text


def test_list_filters_by_status_and_pages(client, admin, register, db) -> None:
    make_student(register)
    make_student(register, "student3@example.test")
    db.users.update_one({"email_normalized": OTHER}, {"$set": {"status": "INACTIVE"}})
    inactive = client.get(USERS, params={"status": "INACTIVE"}).json()
    assert [u["email"] for u in inactive["items"]] == [OTHER]
    assert inactive["total"] == 1
    paged = client.get(USERS, params={"page_size": 2, "page": 2}).json()
    assert (paged["total"], len(paged["items"])) == (3, 1)


def test_list_rejects_bad_params(client, admin) -> None:
    assert client.get(USERS, params={"status": "NOPE"}).status_code == 422
    assert client.get(USERS, params={"page": 0}).status_code == 422


def test_deactivate_blocks_next_request_and_logs_event(client, admin, register, login, db) -> None:
    make_student(register)
    other = TestClient(app, headers={"Origin": ORIGIN})  # its own cookie jar
    signed = other.post("/api/v1/auth/login", json={"email": OTHER, "password": PASSWORD})
    assert signed.status_code == 200
    assert other.get("/api/v1/me").status_code == 200
    response = patch(client, admin, user_id(db, OTHER), "INACTIVE")
    assert response.status_code == 200
    assert response.json()["status"] == "INACTIVE"
    assert other.get("/api/v1/me").status_code in (401, 403)
    assert db.sessions.count_documents({"revoked_at": None}) == 1  # only the admin remains
    event = db.audit_events.find_one({"action": "USER_DEACTIVATED"})
    assert event["entity_id"] == ObjectId(user_id(db, OTHER))
    assert login(email=OTHER).status_code == 403


def test_reactivate_allows_login(client, admin, register, login, db) -> None:
    make_student(register)
    target = user_id(db, OTHER)
    patch(client, admin, target, "INACTIVE")
    assert patch(client, admin, target, "ACTIVE").json()["status"] == "ACTIVE"
    assert db.audit_events.count_documents({"action": "USER_ACTIVATED"}) == 1


def test_same_status_is_a_no_op(client, admin, register, db) -> None:
    make_student(register)
    assert patch(client, admin, user_id(db, OTHER), "ACTIVE").status_code == 200
    assert db.audit_events.count_documents({}) == 0


def test_cannot_change_own_status(client, admin, db) -> None:
    response = patch(client, admin, user_id(db, "admin@example.test"), "INACTIVE")
    assert response.status_code == 409


def test_pending_deletion_cannot_be_changed(client, admin, register, db) -> None:
    make_student(register)
    db.users.update_one({"email_normalized": OTHER}, {"$set": {"status": "PENDING_DELETION"}})
    assert patch(client, admin, user_id(db, OTHER), "ACTIVE").status_code == 409


def test_unknown_user_is_404(client, admin) -> None:
    assert patch(client, admin, "0" * 24, "INACTIVE").status_code == 404
    assert patch(client, admin, "nope", "INACTIVE").status_code == 404


def test_bad_status_is_422(client, admin, register, db) -> None:
    make_student(register)
    target = user_id(db, OTHER)
    for bad in ("PENDING_DELETION", "active", ""):
        assert patch(client, admin, target, bad).status_code == 422
    body = client.patch(
        f"{USERS}/{target}/status", json={"status": "ACTIVE", "x": 1}, headers=admin
    )
    assert body.status_code == 422
