"""D62: a subject's and a topic's stored content count follows publishing and withdrawing
(API-07, API-08), instead of staying at what the last load wrote."""

import pytest
from bson import ObjectId

from tests.content_samples import (
    MATERIALS,
    QUESTIONS,
    SOURCE,
    SUBJECT,
    TOPIC,
    material,
    mcq,
    seed_catalogue,
)


@pytest.fixture(autouse=True)
def _sample_catalogue(db) -> None:
    seed_catalogue(db)


def counts(db) -> tuple[int, int]:
    subject = db.subjects.find_one({"_id": ObjectId(SUBJECT)})["available_content_count"]
    topic = db.topics.find_one({"_id": ObjectId(TOPIC)})["available_content_count"]
    return subject, topic


def review(client, headers, kind, item_id, decision, revision, **extra):
    body = {"decision": decision, "expected_revision": revision, **extra}
    response = client.post(
        f"/api/v1/admin/content/{kind}/{item_id}/review", json=body, headers=headers
    )
    assert response.status_code == 200, response.text
    return response.json()


def publish(client, headers, kind, url, body) -> str:
    created = client.post(url, json=body, headers=headers)
    assert created.status_code == 201, created.text
    item_id = created.json()["id"]
    review(client, headers, kind, item_id, "SUBMIT", 1)
    review(client, headers, kind, item_id, "APPROVE", 2)
    return item_id


@pytest.mark.parametrize(
    ("kind", "url", "body"),
    [("resource", MATERIALS, material()), ("question", QUESTIONS, mcq())],
)
def test_publishing_and_withdrawing_move_the_counts(client, admin, db, kind, url, body) -> None:
    assert counts(db) == (0, 0)

    item_id = publish(client, admin, kind, url, body)
    assert counts(db) == (1, 1)

    review(client, admin, kind, item_id, "WITHDRAW", 3, reason="Out of date")
    assert counts(db) == (0, 0)


def test_the_count_adds_resources_and_questions_and_ignores_unpublished(client, admin, db) -> None:
    publish(client, admin, "resource", MATERIALS, material(title="First"))
    publish(client, admin, "resource", MATERIALS, material(title="Second"))
    publish(client, admin, "question", QUESTIONS, mcq())
    client.post(MATERIALS, json=material(title="Still a draft"), headers=admin)

    assert counts(db) == (3, 3)


def test_a_new_version_of_a_question_does_not_count_twice(client, admin, db) -> None:
    question_id = publish(client, admin, "question", QUESTIONS, mcq())
    revised = client.patch(
        f"{QUESTIONS}/{question_id}",
        json={"expected_revision": 3, "prompt": "Better question?"},
        headers=admin,
    )
    assert revised.status_code == 200, revised.text
    new_id = revised.json()["id"]
    review(client, admin, "question", new_id, "SUBMIT", 1)
    review(client, admin, "question", new_id, "APPROVE", 2)

    assert db.question_versions.count_documents({"status": "PUBLISHED"}) == 1
    assert counts(db) == (1, 1)


def test_a_topic_the_item_does_not_name_keeps_its_count(client, admin, db) -> None:
    other = ObjectId()
    db.topics.insert_one(
        {
            "_id": other,
            "subject_id": ObjectId(SUBJECT),
            "parent_id": None,
            "code": "SAMPLE-2",
            "name": "Other topic",
            "syllabus_version": "2026",
            "display_order": 2,
            "available_content_count": 7,
        }
    )
    publish(client, admin, "resource", MATERIALS, material())

    assert db.topics.find_one({"_id": other})["available_content_count"] == 7
    assert db.sources.find_one({"_id": ObjectId(SOURCE)}) is not None
