"""M06 API-31 POST /admin/questions/generate: template drafts stay hidden until completed."""

import pytest
from bson import ObjectId

from app.services import question_templates
from tests.content_samples import RUBRIC, SOURCE, rubric_record
from tests.factories.learning import SUBJECT, T1, make_subject, make_topic

GENERATE = "/api/v1/admin/questions/generate"
TEMPLATES = "/api/v1/admin/questions/templates"


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics", "sources"):
        db.drop_collection(name)
    make_subject(db)
    make_topic(db, T1)
    db.sources.insert_one({"_id": ObjectId(SOURCE), "title": "Synthetic notes"})


def body(**overrides) -> dict:
    return {"topic_id": T1, "template_id": "EXPLAIN", "source_ids": [SOURCE], **overrides}


def generate(client, headers, **overrides):
    return client.post(GENERATE, json=body(**overrides), headers=headers)


def test_requires_an_admin(client, signed_in) -> None:
    assert client.post(GENERATE, json=body(), headers=signed_in).status_code == 403
    assert client.get(TEMPLATES).status_code == 403


def test_lists_the_templates(client, admin) -> None:
    items = client.get(TEMPLATES).json()
    assert [t["id"] for t in items] == [t.id for t in question_templates.TEMPLATES]
    assert "<topic>" in items[0]["example"]


def test_generate_stores_a_labelled_draft(client, admin, db) -> None:
    response = generate(client, admin)
    assert response.status_code == 201, response.text
    out = response.json()
    assert (out["status"], out["version"], out["generator"]) == ("DRAFT", 1, "TEMPLATE")
    assert "Topic 1" in out["prompt"] and "Synthetic notes" in out["prompt"]
    assert out["missing"] == ["rubric_version_id"]
    stored = db.question_versions.find_one({"_id": ObjectId(out["id"])})
    assert stored["generated"] is True and stored["generator"] == "TEMPLATE"
    assert stored["subject_id"] == ObjectId(SUBJECT)
    assert stored["topic_ids"] == [ObjectId(T1)]
    assert stored["source_id"] == ObjectId(SOURCE)
    assert stored["rubric_version_id"] is None


def test_each_template_makes_its_own_type(client, admin) -> None:
    for template in question_templates.TEMPLATES:
        out = generate(client, admin, template_id=template.id).json()
        detail = client.get(f"/api/v1/admin/questions/{out['id']}").json()
        assert detail["type"] == template.type
        assert detail["generator"] == "TEMPLATE"


@pytest.mark.parametrize(
    ("overrides", "path"),
    [
        ({"template_id": "NOPE"}, "template_id"),
        ({"topic_id": "9" * 24}, "topic_id"),
        ({"source_ids": ["9" * 24]}, "source_ids"),
        ({"source_ids": [SOURCE, SOURCE]}, "source_ids"),
    ],
)
def test_unknown_references_are_422(client, admin, db, overrides, path) -> None:
    response = generate(client, admin, **overrides)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["path"] == path
    assert db.question_versions.count_documents({}) == 0


@pytest.mark.parametrize("overrides", [{"source_ids": []}, {"topic_id": "x"}, {"extra": 1}])
def test_bad_shape_is_422(client, admin, overrides) -> None:
    assert generate(client, admin, **overrides).status_code == 422


def test_cannot_be_reviewed_until_a_rubric_is_attached(client, admin, db) -> None:
    out = generate(client, admin).json()
    review = f"/api/v1/admin/content/question/{out['id']}/review"
    response = client.post(
        review, json={"decision": "SUBMIT", "expected_revision": 1}, headers=admin
    )
    assert response.status_code == 422
    assert db.question_versions.find_one({"_id": ObjectId(out["id"])})["status"] == "DRAFT"

    revised = client.patch(
        f"/api/v1/admin/questions/{out['id']}",
        json={"expected_revision": 1, "rubric_version_id": RUBRIC},
        headers=admin,
    )
    assert revised.status_code == 200, revised.text
    new_id = revised.json()["id"]
    stored = db.question_versions.find_one({"_id": ObjectId(new_id)})
    assert stored["generator"] == "TEMPLATE" and stored["template_id"] == "EXPLAIN"

    rubric_record(db, stored["type"], str(stored["subject_id"]))  # D55: a real, matching rubric
    review = f"/api/v1/admin/content/question/{new_id}/review"
    response = client.post(
        review, json={"decision": "SUBMIT", "expected_revision": 1}, headers=admin
    )
    assert response.status_code == 200
    detail = client.get(f"/api/v1/admin/questions/{new_id}").json()
    assert detail["generator"] == "TEMPLATE"


def test_a_draft_is_not_counted_by_trends_or_practice(client, admin, db) -> None:
    generate(client, admin)
    assert db.question_versions.count_documents({"status": "PUBLISHED"}) == 0


def test_subtopics_are_named_in_the_prompt(client, admin, db) -> None:
    db.topics.insert_many(
        [
            {"subject_id": ObjectId(SUBJECT), "parent_id": ObjectId(T1), "name": "Child A"},
            {"subject_id": ObjectId(SUBJECT), "parent_id": ObjectId(T1), "name": "Child B"},
        ]
    )
    prompt = generate(client, admin).json()["prompt"]
    assert prompt.endswith("Refer in particular to: Child A; Child B.")


def test_no_subtopics_means_no_extra_sentence(client, admin) -> None:
    assert "Refer in particular" not in generate(client, admin).json()["prompt"]


def test_the_same_template_and_topic_is_not_drafted_twice(client, admin, db) -> None:
    assert generate(client, admin).status_code == 201
    again = generate(client, admin)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "DUPLICATE_DRAFT"
    assert db.question_versions.count_documents({}) == 1
    assert generate(client, admin, template_id="DISCUSS").status_code == 201


def test_a_withdrawn_draft_frees_the_template(client, admin, db) -> None:
    first = generate(client, admin).json()
    db.question_versions.update_one(
        {"_id": ObjectId(first["id"])}, {"$set": {"status": "REJECTED"}}
    )
    assert generate(client, admin).status_code == 201


def test_published_rubrics_are_suggested_not_attached(client, admin, db) -> None:
    base = {"subject_id": ObjectId(SUBJECT), "question_type": "DESCRIPTIVE"}
    good = db.rubric_versions.insert_one(
        {**base, "rubric_id": ObjectId(), "version": 1, "title": "Good", "status": "PUBLISHED"}
    ).inserted_id
    db.rubric_versions.insert_one(
        {**base, "rubric_id": ObjectId(), "version": 1, "title": "Draft", "status": "DRAFT"}
    )
    db.rubric_versions.insert_one(
        {
            **base,
            "rubric_id": ObjectId(),
            "version": 1,
            "question_type": "ESSAY",
            "title": "Other type",
            "status": "PUBLISHED",
        }
    )
    out = generate(client, admin).json()
    assert out["suggested_rubrics"] == [{"id": str(good), "title": "Good"}]
    assert out["missing"] == ["rubric_version_id"]
    stored = db.question_versions.find_one({"_id": ObjectId(out["id"])})
    assert stored["rubric_version_id"] is None
