"""M01 API-41 POST /me/activity. Synthetic resources, inserted straight into the test database."""

from datetime import timedelta

import pytest
from bson import ObjectId

from app.repositories import activity_events
from app.services.clock import utc_now
from tests.factories.learning import SUBJECT, T1

URL = "/api/v1/me/activity"
PUBLISHED = ObjectId("f" * 24)
DRAFT = ObjectId("d" * 24)
WITHDRAWN = ObjectId("c" * 24)


def _resource(db, _id: ObjectId, status: str) -> None:
    db.resources.insert_one(
        {
            "_id": _id,
            "type": "NOTE",
            "title": f"Synthetic {status.lower()} notes",
            "subject_id": ObjectId(SUBJECT),
            "topic_ids": [ObjectId(T1)],
            "source_id": ObjectId("e" * 24),
            "status": status,
            "revision": 1,
        }
    )


@pytest.fixture(autouse=True)
def _resources(db) -> None:
    db.drop_collection("activity_events")
    _resource(db, PUBLISHED, "PUBLISHED")
    _resource(db, DRAFT, "DRAFT")
    _resource(db, WITHDRAWN, "WITHDRAWN")


def _user_id(db) -> ObjectId:
    return db.users.find_one({"role": "STUDENT"})["_id"]


def test_needs_a_session_and_a_csrf_token(client, register, login) -> None:
    body = {"resource_id": str(PUBLISHED), "event": "OPENED"}
    assert client.post(URL, json=body).status_code == 401
    assert register().status_code == 201 and login().status_code == 200
    response = client.post(URL, json=body)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


@pytest.mark.parametrize("event", ["OPENED", "DOWNLOADED"])
def test_records_an_event_for_the_signed_in_user(client, signed_in, db, event) -> None:
    before = utc_now()
    response = client.post(
        URL, json={"resource_id": str(PUBLISHED), "event": event}, headers=signed_in
    )
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"id", "resource_id", "event", "at"}
    assert body["resource_id"] == str(PUBLISHED) and body["event"] == event
    stored = db.activity_events.find_one({"_id": ObjectId(body["id"])})
    assert stored["user_id"] == _user_id(db)
    assert stored["resource_id"] == PUBLISHED and stored["event"] == event
    gap = stored["at"].replace(tzinfo=None) - before.replace(tzinfo=None)
    assert timedelta(seconds=-1) <= gap <= timedelta(minutes=1)


def test_every_open_is_its_own_row(client, signed_in, db) -> None:
    body = {"resource_id": str(PUBLISHED), "event": "OPENED"}
    first = client.post(URL, json=body, headers=signed_in).json()
    second = client.post(URL, json=body, headers=signed_in).json()
    assert first["id"] != second["id"]
    assert db.activity_events.count_documents({"resource_id": PUBLISHED}) == 2


@pytest.mark.parametrize("resource_id", [str(DRAFT), str(WITHDRAWN), "a" * 24, "not-an-id"])
def test_unpublished_or_unknown_resource_is_404(client, signed_in, db, resource_id) -> None:
    body = {"resource_id": resource_id, "event": "OPENED"}
    response = client.post(URL, json=body, headers=signed_in)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert db.activity_events.count_documents({}) == 0


@pytest.mark.parametrize(
    "body",
    [
        {"resource_id": str(PUBLISHED), "event": "VIEWED"},
        {"resource_id": str(PUBLISHED)},
        {"event": "OPENED"},
        {"resource_id": str(PUBLISHED), "event": "OPENED", "user_id": "b" * 24},
        {"resource_id": str(PUBLISHED), "event": "OPENED", "at": "2020-01-01T00:00:00Z"},
    ],
)
def test_rejects_bad_bodies_and_server_owned_fields(client, signed_in, db, body) -> None:
    assert client.post(URL, json=body, headers=signed_in).status_code == 422
    assert db.activity_events.count_documents({}) == 0


def test_recorded_open_feeds_the_recommendation_reader(client, signed_in, db) -> None:
    body = {"resource_id": str(PUBLISHED), "event": "DOWNLOADED"}
    assert client.post(URL, json=body, headers=signed_in).status_code == 201
    user_id = _user_id(db)
    assert activity_events.opened_resource_ids(user_id, [PUBLISHED, DRAFT]) == {PUBLISHED}
    assert activity_events.opened_resource_ids(ObjectId(), [PUBLISHED]) == set()
