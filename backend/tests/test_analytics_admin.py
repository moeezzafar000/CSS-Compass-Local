"""API-38 GET /admin/analytics."""

from datetime import UTC, datetime

import pytest
from bson import ObjectId
from pymongo.errors import ServerSelectionTimeoutError

from app.repositories import analytics
from tests.analytics_samples import attempt, event, reset, resource

URL = "/api/v1/admin/analytics"
DAY = datetime(2026, 12, 7, 6, tzinfo=UTC)
OLD = datetime(2026, 10, 1, 6, tzinfo=UTC)


@pytest.fixture
def seeded(db) -> dict:
    reset(db)
    first, second, third = ObjectId(), ObjectId(), ObjectId()
    notes = resource(db, "Notes")
    paper = resource(db, "Paper")
    gone = resource(db, "Gone", "WITHDRAWN")
    resource(db, "Draft", "DRAFT")
    attempt(db, first)
    attempt(db, first, status="EVALUATION_FAILED")
    attempt(db, second, status="IN_PROGRESS", submitted_at=None)
    attempt(db, third, started_at=OLD, submitted_at=OLD)
    reader = ObjectId()  # opened material but never attempted anything
    event(db, reader, notes, "OPENED", DAY)
    event(db, reader, notes, "DOWNLOADED", DAY)
    event(db, first, paper, "OPENED", DAY)
    for _ in range(5):
        event(db, first, gone, "OPENED", DAY)
    event(db, first, paper, "OPENED", OLD)
    return {"notes": str(notes), "paper": str(paper), "gone": str(gone)}


def _keys(value) -> set[str]:
    if isinstance(value, dict):
        return set(value) | {k for v in value.values() for k in _keys(v)}
    if isinstance(value, list):
        return {k for v in value for k in _keys(v)}
    return set()


def test_no_session_is_401(client) -> None:
    assert client.get(URL).status_code == 401


def test_student_is_403(client, signed_in) -> None:
    response = client.get(URL)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_counts_in_a_range(client, admin, seeded) -> None:
    body = client.get(URL, params={"from": "2026-12-01", "to": "2026-12-31"}).json()
    # first, second and the reader; the third student was only active in October.
    assert body["active_users"] == 3
    assert body["attempts_started"] == 3
    assert body["attempts_submitted"] == 2
    assert body["evaluations_failed"] == 1
    assert body["content_by_status"] == {
        "DRAFT": 1,
        "PENDING_REVIEW": 0,
        "PUBLISHED": 2,
        "REJECTED": 0,
        "WITHDRAWN": 1,
    }
    # Opens of a withdrawn resource still happened, but it is not listed.
    assert body["resource_opens"] == {"OPENED": 7, "DOWNLOADED": 1}
    assert body["top_resources"] == [
        {"resource_id": seeded["notes"], "title": "Notes", "opens": 2},
        {"resource_id": seeded["paper"], "title": "Paper", "opens": 1},
    ]
    assert body["range"] == {"from": "2026-12-01", "to": "2026-12-31"}


def test_without_a_range_everything_counts(client, admin, seeded) -> None:
    body = client.get(URL).json()
    assert body["active_users"] == 4
    assert body["attempts_started"] == 4
    assert body["attempts_submitted"] == 3
    assert body["range"] == {"from": None, "to": None}


def test_response_carries_nothing_about_a_person(client, admin, seeded) -> None:
    keys = _keys(client.get(URL).json())
    for forbidden in ("user_id", "email", "answer", "responses", "snapshots", "mark", "name"):
        assert forbidden not in keys


def test_empty_platform_is_zero_counts(client, admin, db) -> None:
    reset(db)
    body = client.get(URL).json()
    assert body["attempts_started"] == 0
    assert body["top_resources"] == []


def test_top_resources_stop_at_ten(client, admin, db) -> None:
    reset(db)
    for number in range(12):
        event(db, ObjectId(), resource(db, f"R{number}"), "OPENED", DAY)
    assert len(client.get(URL).json()["top_resources"]) == 10


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-12-02", "to": "2026-12-01"},
        {"from": "2025-01-01", "to": "2026-12-01"},
        {"from": "yesterday"},
        {"user_id": "0" * 24},
    ],
)
def test_bad_queries_are_422(client, admin, params) -> None:
    response = client.get(URL, params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_database_failure_is_503(client, admin, monkeypatch) -> None:
    def fail(*_args, **_kwargs):
        raise ServerSelectionTimeoutError("down")

    monkeypatch.setattr(analytics, "resource_status_counts", fail)
    response = client.get(URL)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DEPENDENCY_UNAVAILABLE"
