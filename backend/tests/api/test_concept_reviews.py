"""D40: "Review this concept" on API-20 GET /me/recommendations (M04 with M05).

A key point not detected in the student's latest written answer becomes a separate suggestion
with the published notes the frozen rubric links to it. The topic suggestions do not change.
"""

from datetime import timedelta
from typing import Any

import pytest
from bson import ObjectId

from tests.conftest import EMAIL
from tests.factories.learning import (
    BASE_TIME,
    OTHER_SUBJECT,
    SUBJECT,
    T1,
    T2,
    make_marked_attempt,
    make_resource,
    make_subject,
    make_topic,
    oid,
    question,
    seed_catalogue,
    seed_worked_example,
)

URL = "/api/v1/me/recommendations"
COLLECTIONS = (
    "attempts",
    "evaluations",
    "subjects",
    "topics",
    "resources",
    "activity_events",
    "recommendation_snapshots",
)
NOTE_1, NOTE_2, NOTE_DRAFT = oid("f", 1), oid("f", 2), oid("f", 3)


@pytest.fixture(autouse=True)
def _clean(db) -> None:
    for name in COLLECTIONS:
        db.drop_collection(name)


@pytest.fixture
def user_id(db, signed_in) -> ObjectId:
    return db.users.find_one({"email_normalized": EMAIL})["_id"]


@pytest.fixture
def catalogue(db) -> None:
    seed_catalogue(db)
    make_resource(db, NOTE_1, "NOTE", [T1])
    make_resource(db, NOTE_2, "NOTE", [T2])
    make_resource(db, NOTE_DRAFT, "NOTE", [T1], status="DRAFT")


RUBRIC_LINKS = {"c1": [NOTE_1], "c2": [NOTE_2, NOTE_1], "c3": [], "c4": [NOTE_DRAFT]}


def written_attempt(
    db,
    user_id: ObjectId,
    statuses: dict[str, str],
    *,
    n: int = 20,
    links: dict[str, list[str]] | None = None,
    item_status: str = "FEEDBACK_READY",
    submitted_at=BASE_TIME,
    subject_id: str = SUBJECT,
    status: str = "COMPLETED",
) -> ObjectId:
    """A marked attempt with one DESCRIPTIVE answer in the stored M09/M05 shape."""
    links = RUBRIC_LINKS if links is None else links
    attempt_id = ObjectId()
    concepts = [
        {"id": cid, "description": f"Point {cid}", "resource_ids": [ObjectId(r) for r in rids]}
        for cid, rids in links.items()
    ]
    db.attempts.insert_one(
        {
            "_id": attempt_id,
            "user_id": user_id,
            "subject_id": ObjectId(subject_id),
            "mode": "TOPIC",
            "status": status,
            "active": False,
            "snapshots": [
                {
                    "question_id": ObjectId(question(n)),
                    "version": 1,
                    "type": "DESCRIPTIVE",
                    "prompt": f"Discuss question {n}.",
                    "topic_ids": [ObjectId(T1)],
                    "max_mark": 20,
                    "rubric": {"concepts": concepts},
                }
            ],
            "responses": [],
            "started_at": submitted_at - timedelta(minutes=30),
            "submitted_at": submitted_at,
            "evaluation_revision": 1,
            "revision": 1,
        }
    )
    result: dict[str, Any] = {
        "question_id": ObjectId(question(n)),
        "type": "DESCRIPTIVE",
        "method": "SEMANTIC_FEEDBACK",
        "item_status": item_status,
        "mark": None,
        "max_mark": 20,
        "coverage_index": None,
        "index_status": "VALIDATION_PENDING",
        "concepts": [
            {"id": cid, "description": f"Point {cid}", "status": s, "resource_links": []}
            for cid, s in statuses.items()
        ],
        "feedback": [],
        "resource_links": [],
    }
    db.evaluations.insert_one(
        {
            "attempt_id": attempt_id,
            "user_id": user_id,
            "revision": 1,
            "config_hash": "synthetic",
            "result_items": [result],
            "overall_mark": None,
            "created_at": submitted_at + timedelta(minutes=1),
        }
    )
    return attempt_id


MIXED = {"c1": "not_detected", "c2": "not_detected", "c3": "not_detected", "c4": "detected"}


def reviews(client, **params) -> list[dict]:
    response = client.get(URL, params=params)
    assert response.status_code == 200, response.text
    return response.json()["concept_reviews"]


def test_each_missed_point_links_its_published_notes(private_result, client, db, user_id, catalogue) -> None:
    attempt_id = written_attempt(db, user_id, MIXED)
    body = private_result(client.get(URL).json())
    found = body["concept_reviews"]
    assert [(r["concept_id"], [x["id"] for x in r["resources"]]) for r in found] == [
        ("c1", [NOTE_1]),
        ("c2", [NOTE_2, NOTE_1]),  # the rubric's order
        ("c3", []),
    ]
    first = found[0]
    assert first["reason"] == "CONCEPT_NOT_DETECTED"
    assert first["message"].startswith("The checker did not detect this point")
    assert "not a mark" in first["message"]
    assert (first["attempt_id"], first["evaluation_revision"]) == (str(attempt_id), 1)
    assert (first["question_prompt"], first["subject_name"]) == (
        "Discuss question 20.",
        "Subject 1",
    )
    assert first["concept_description"] == "Point c1"
    assert found[2]["no_resource_available"] is True
    assert found[0]["no_resource_available"] is False
    assert "revision" not in first["resources"][0]
    # A written answer has no mark, so it never makes the topic rule leave its cold start.
    assert body["cold_start"] is True


def test_detected_uncertain_and_not_assessed_points_give_none(
    client, db, user_id, catalogue
) -> None:
    written_attempt(
        db,
        user_id,
        {"c1": "detected", "c2": "uncertain", "c3": "not_assessed", "c4": "detected"},
    )
    assert reviews(client) == []


def test_a_draft_or_withdrawn_note_is_not_linked(private_result, client, db, user_id, catalogue) -> None:
    written_attempt(db, user_id, {"c1": "not_detected", "c4": "not_detected"})
    found = private_result(client.get(URL).json())["concept_reviews"]
    assert [(r["concept_id"], r["resources"], r["no_resource_available"]) for r in found][1] == (
        "c4",
        [],
        True,
    )
    db.resources.update_one({"_id": ObjectId(NOTE_1)}, {"$set": {"status": "WITHDRAWN"}})
    assert reviews(client)[0]["resources"] == []


def test_only_the_latest_answer_to_a_question_counts(private_result, client, db, user_id, catalogue) -> None:
    written_attempt(db, user_id, MIXED)
    written_attempt(
        db,
        user_id,
        {"c1": "detected", "c2": "not_detected", "c3": "detected", "c4": "detected"},
        submitted_at=BASE_TIME + timedelta(days=1),
    )
    assert [r["concept_id"] for r in private_result(client.get(URL).json())["concept_reviews"]] == ["c2"]


def test_latest_answer_without_feedback_gives_no_suggestion(client, db, user_id, catalogue) -> None:
    written_attempt(db, user_id, MIXED)
    written_attempt(
        db, user_id, {}, item_status="FEEDBACK_UNAVAILABLE", submitted_at=BASE_TIME + timedelta(1)
    )
    assert reviews(client) == []


def test_unmarked_attempts_do_not_count(client, db, user_id, catalogue) -> None:
    for status in ("SUBMITTED", "EVALUATING", "EVALUATION_FAILED", "IN_PROGRESS"):
        written_attempt(db, user_id, MIXED, status=status)
    assert reviews(client) == []


def test_newest_answer_first_and_at_most_five(private_result, client, db, user_id, catalogue) -> None:
    written_attempt(db, user_id, MIXED, n=21)
    written_attempt(db, user_id, MIXED, n=22, submitted_at=BASE_TIME + timedelta(hours=1))
    found = private_result(client.get(URL).json())["concept_reviews"]
    assert [(r["question_id"], r["concept_id"]) for r in found] == [
        (question(22), "c1"),
        (question(22), "c2"),
        (question(22), "c3"),
        (question(21), "c1"),
        (question(21), "c2"),
    ]


def test_filters_apply(client, db, user_id, catalogue) -> None:
    make_subject(db, OTHER_SUBJECT, order=2)
    make_topic(db, oid("b", 9), OTHER_SUBJECT, order=9)
    written_attempt(db, user_id, MIXED, n=21)
    written_attempt(db, user_id, MIXED, n=22, subject_id=OTHER_SUBJECT)
    assert {r["question_id"] for r in reviews(client, subject_id=SUBJECT)} == {question(21)}
    assert reviews(client, question_type="MCQ") == []
    assert len(reviews(client, question_type="DESCRIPTIVE")) == 5
    later = (BASE_TIME + timedelta(days=1)).isoformat()
    assert reviews(client, **{"from": later}) == []


def test_topic_suggestions_are_unchanged(client, db, user_id, catalogue) -> None:
    seed_worked_example(db, user_id)
    before = client.get(URL).json()
    db.drop_collection("recommendation_snapshots")
    written_attempt(db, user_id, MIXED, submitted_at=BASE_TIME + timedelta(days=3))
    after = client.get(URL).json()
    assert after["items"] == before["items"]
    assert (after["cold_start"], after["message"]) == (before["cold_start"], before["message"])
    assert len(after["concept_reviews"]) == 3


def test_another_students_answers_are_not_used(client, db, user_id, catalogue) -> None:
    written_attempt(db, ObjectId(), MIXED)
    assert reviews(client) == []


def test_the_record_keeps_the_reviews_and_reopens_them(private_result, client, db, user_id, catalogue) -> None:
    attempt_id = written_attempt(db, user_id, MIXED)
    body = client.get(URL).json()
    assert body["items"]  # cold start topic suggestions are stored too
    record_id = body["snapshot_id"]
    stored = db.recommendation_snapshots.find_one({"_id": ObjectId(record_id)})
    assert stored["schema_version"] == 2
    assert [r["concept_id"] for r in stored["concept_reviews"]] == ["c1", "c2", "c3"]
    assert "question_prompt" not in stored["concept_reviews"][0]  # references, not content
    db.resources.update_one({"_id": ObjectId(NOTE_2)}, {"$set": {"status": "WITHDRAWN"}})
    reopened = private_result(client.get(f"{URL}/records/{record_id}").json())
    second = reopened["concept_reviews"][1]
    assert (second["concept_id"], second["attempt_id"]) == ("c2", str(attempt_id))
    assert [(r["resource_id"], r["available"]) for r in second["resources"]] == [
        (NOTE_2, False),
        (NOTE_1, True),
    ]
    assert second["resources"][0]["title"] is None
    page = client.get(f"{URL}/records").json()
    assert page["items"][0]["suggestions"] == len(body["items"]) + 3


def test_a_record_with_only_reviews_is_stored(client, db, user_id) -> None:
    make_subject(db)  # a syllabus with no topics: no topic suggestion at all
    make_resource(db, NOTE_1, "NOTE", [T1])
    written_attempt(db, user_id, {"c1": "not_detected"}, links={"c1": [NOTE_1]})
    body = client.get(URL).json()
    assert body["items"] == [] and len(body["concept_reviews"]) == 1
    assert body["snapshot_id"] is not None


def test_objective_marks_in_the_same_attempt_still_count(client, db, user_id, catalogue) -> None:
    item = {"question_id": question(1), "type": "MCQ", "topic_ids": [T2], "max_mark": 1, "mark": 0}
    make_marked_attempt(db, user_id, [item])
    written_attempt(db, user_id, MIXED)
    body = client.get(URL).json()
    assert body["cold_start"] is False
    assert len(body["concept_reviews"]) == 3
