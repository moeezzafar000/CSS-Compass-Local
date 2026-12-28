"""M03: API-40 GET /me/attempts."""

from datetime import timedelta

import pytest
from bson import ObjectId

from tests.factories.learning import BASE_TIME, OTHER_SUBJECT, SUBJECT, make_subject
from tests.factories.practice import make_question

HISTORY = "/api/v1/me/attempts"


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)


def test_requires_a_session(client) -> None:
    assert client.get(HISTORY).status_code == 401


def test_lists_own_attempts_newest_first(client, signed_in, db) -> None:
    make_question(db, 1)
    make_question(db, 2, "DESCRIPTIVE", subject_id=OTHER_SUBJECT)
    first = client.post(
        "/api/v1/attempts",
        json={"mode": "QUESTION_BANK", "subject_id": SUBJECT},
        headers=signed_in,
    ).json()["id"]
    # A practice attempt needs an answer before it can be submitted (FR-023).
    qid = db.attempts.find_one({"_id": ObjectId(first)})["snapshots"][0]["question_id"]
    client.put(
        f"/api/v1/attempts/{first}/responses/{qid}",
        json={"selected_option_id": "A", "expected_revision": 0},
        headers=signed_in,
    )
    assert client.post(f"/api/v1/attempts/{first}/submit", headers=signed_in).status_code == 202
    db.attempts.update_one(
        {"_id": ObjectId(first)}, {"$set": {"started_at": BASE_TIME - timedelta(days=1)}}
    )
    second = client.post(
        "/api/v1/attempts",
        json={"mode": "MOCK_PAPER", "subject_id": OTHER_SUBJECT, "timed": True},
        headers=signed_in,
    ).json()["id"]
    db.attempts.insert_one({"user_id": ObjectId(), "mode": "TOPIC", "status": "SUBMITTED"})

    body = client.get(HISTORY).json()
    assert body["total"] == 2
    assert [i["id"] for i in body["items"]] == [second, first]
    newest = body["items"][0]
    assert newest["mode"] == "MOCK_PAPER" and newest["status"] == "IN_PROGRESS"
    assert newest["deadline"] is not None and newest["submitted_at"] is None
    assert newest["max_mark"] == 20.0 and newest["question_count"] == 1
    assert newest["overall_mark"] is None

    submitted = client.get(HISTORY, params={"status": "SUBMITTED"}).json()["items"]
    assert [i["id"] for i in submitted] == [first]
    assert client.get(HISTORY, params={"mode": "TOPIC"}).json()["total"] == 0
    page = client.get(HISTORY, params={"page": 2, "page_size": 1}).json()
    assert [i["id"] for i in page["items"]] == [first]


@pytest.mark.parametrize("params", [{"status": "DONE"}, {"page_size": 51}, {"other": 1}])
def test_bad_filters(client, signed_in, params) -> None:
    assert client.get(HISTORY, params=params).status_code == 422
