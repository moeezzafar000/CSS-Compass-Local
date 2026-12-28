"""M10 FR-055 (D55): publishing checks the type, the references and the mark sums.

A draft may name any well-formed id; submitting or approving it checks the stored version as
a whole. A rubric's reviewer criteria must add up to the pilot total. Synthetic data only.
"""

import pytest
from bson import ObjectId

from tests.content_samples import (
    QUESTIONS,
    RUBRIC,
    RUBRICS,
    SOURCE,
    SUBJECT,
    TOPIC,
    criterion,
    essay_rubric,
    mcq,
    seed_catalogue,
    written,
)


def review(client, headers, kind, item_id, decision, revision):
    body = {"decision": decision, "expected_revision": revision}
    return client.post(f"/api/v1/admin/content/{kind}/{item_id}/review", json=body, headers=headers)


def create(client, admin, body) -> str:
    response = client.post(QUESTIONS, json=body, headers=admin)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def issue(response) -> tuple[int, str, str]:
    field = response.json()["error"]["fields"][0]
    return response.status_code, field["path"], field["issue"]


@pytest.fixture(autouse=True)
def _clean(db) -> None:
    for name in ("subjects", "topics", "sources", "rubric_versions"):
        db.drop_collection(name)


def test_a_question_with_real_references_publishes(client, admin, db) -> None:
    seed_catalogue(db)
    version = create(client, admin, mcq())
    assert review(client, admin, "question", version, "SUBMIT", 1).status_code == 200
    assert review(client, admin, "question", version, "APPROVE", 2).json()["status"] == "PUBLISHED"


@pytest.mark.parametrize(
    ("drop", "path"),
    [("subjects", "subject_id"), ("topics", "topic_ids"), ("sources", "source_id")],
)
def test_a_missing_reference_stops_submission(client, admin, db, drop, path) -> None:
    seed_catalogue(db)
    version = create(client, admin, mcq())
    db.drop_collection(drop)
    assert issue(review(client, admin, "question", version, "SUBMIT", 1)) == (422, path, "unknown")
    assert db.question_versions.find_one({"_id": ObjectId(version)})["status"] == "DRAFT"


def test_a_topic_of_another_subject_stops_submission(client, admin, db) -> None:
    seed_catalogue(db)
    db.topics.update_one({"_id": ObjectId(TOPIC)}, {"$set": {"subject_id": ObjectId("9" * 24)}})
    version = create(client, admin, mcq())
    response = review(client, admin, "question", version, "SUBMIT", 1)
    assert issue(response) == (422, "topic_ids", "wrong_subject")


def test_approval_checks_again(client, admin, db) -> None:
    seed_catalogue(db)
    version = create(client, admin, mcq())
    assert review(client, admin, "question", version, "SUBMIT", 1).status_code == 200
    db.drop_collection("sources")
    response = review(client, admin, "question", version, "APPROVE", 2)
    assert issue(response) == (422, "source_id", "unknown")


@pytest.mark.parametrize(
    ("rubric_type", "subject", "expected"),
    [
        (None, SUBJECT, "unknown"),
        ("ESSAY", SUBJECT, "wrong_type"),
        ("DESCRIPTIVE", "9" * 24, "wrong_subject"),
    ],
)
def test_a_written_question_needs_a_matching_rubric(
    client, admin, db, rubric_type, subject, expected
) -> None:
    seed_catalogue(db, "DESCRIPTIVE")
    if rubric_type is None:
        db.drop_collection("rubric_versions")
    else:
        db.rubric_versions.update_one(
            {"_id": ObjectId(RUBRIC)},
            {"$set": {"question_type": rubric_type, "subject_id": ObjectId(subject)}},
        )
    version = create(client, admin, written("DESCRIPTIVE"))
    response = review(client, admin, "question", version, "SUBMIT", 1)
    assert issue(response) == (422, "rubric_version_id", expected)


def test_a_stored_version_that_breaks_the_type_rules_is_refused(client, admin, db) -> None:
    seed_catalogue(db)
    version = create(client, admin, mcq())
    db.question_versions.update_one({"_id": ObjectId(version)}, {"$set": {"key": {}}})
    response = review(client, admin, "question", version, "SUBMIT", 1)
    assert response.status_code == 422


def make_rubric(client, admin, db, body) -> str:
    db.subjects.insert_one(
        {
            "_id": ObjectId(body["subject_id"]),
            "code": "ENG-ESSAY",
            "name": "English Essay",
            "group": "COMPULSORY",
            "syllabus_version": "2026",
            "display_order": 1,
            "available_content_count": 0,
        }
    )
    db.sources.insert_one({"_id": ObjectId(SOURCE), "publisher": "Test", "title": "Test"})
    response = client.post(RUBRICS, json=body, headers=admin)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def test_a_pilot_essay_rubric_publishes(client, admin, db) -> None:
    rubric = make_rubric(client, admin, db, essay_rubric())
    assert review(client, admin, "rubric", rubric, "SUBMIT", 1).status_code == 200


@pytest.mark.parametrize(
    ("criteria", "expected"),
    [
        ([criterion(f"h{n}") for n in range(4)], "wrong_total"),
        (
            [criterion(f"h{n}") for n in range(4)]
            + [criterion("h9", max=3, anchors={"0": "a", "1": "b", "2": "c", "3": "d"})],
            "max_not_2",
        ),
    ],
)
def test_essay_rubric_marks_must_add_up_to_the_pilot_total(
    client, admin, db, criteria, expected
) -> None:
    rubric = make_rubric(client, admin, db, essay_rubric(human_criteria=criteria))
    response = review(client, admin, "rubric", rubric, "SUBMIT", 1)
    assert issue(response) == (422, "human_criteria", expected)
