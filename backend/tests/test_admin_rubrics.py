"""API-30, API-47 to API-49 (M05 rubric versions) and their review through API-32."""

import pytest
from bson import ObjectId

from tests.content_samples import (
    ESSAY_SUBJECT,
    PA_SUBJECT,
    RUBRICS,
    SUBJECT,
    concept,
    concept_rubric,
    criterion,
    essay_rubric,
)

GSA_SUBJECT = "9" * 24


@pytest.fixture
def subjects(db):
    db.drop_collection("subjects")
    db.subjects.insert_many(
        [
            {"_id": ObjectId(PA_SUBJECT), "code": "PA", "name": "Pakistan Affairs"},
            {"_id": ObjectId(ESSAY_SUBJECT), "code": "ENG-ESSAY", "name": "English Essay"},
            {"_id": ObjectId(GSA_SUBJECT), "code": "GSA", "name": "General Science"},
        ]
    )
    yield
    db.drop_collection("subjects")


def create(client, headers, body=None):
    return client.post(RUBRICS, json=body or concept_rubric(), headers=headers)


def created(client, headers, body=None) -> str:
    response = create(client, headers, body)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def revise(client, headers, version_id, **body):
    return client.patch(f"{RUBRICS}/{version_id}", json=body, headers=headers)


def review(client, headers, version_id, decision, revision, **extra):
    url = f"/api/v1/admin/content/rubric/{version_id}/review"
    body = {"decision": decision, "expected_revision": revision, **extra}
    return client.post(url, json=body, headers=headers)


def publish(client, headers, version_id) -> None:
    assert review(client, headers, version_id, "SUBMIT", 1).status_code == 200
    assert review(client, headers, version_id, "APPROVE", 2).status_code == 200


def stored(db, version_id) -> dict:
    return db.rubric_versions.find_one({"_id": ObjectId(version_id)})


def paths(response) -> set[str]:
    return {issue["path"] for issue in response.json()["error"]["fields"]}


# ---- API-30 -----------------------------------------------------------------


def test_create_stores_a_draft_version(client, admin, db, subjects) -> None:
    response = create(client, admin)
    assert response.status_code == 201
    body = response.json()
    assert (body["version"], body["status"]) == (1, "DRAFT")
    document = stored(db, body["id"])
    assert document["rubric_id"] == ObjectId(body["rubric_id"])
    assert document["subject_id"] == ObjectId(PA_SUBJECT)
    assert document["source_refs"] == [ObjectId("c" * 24)]
    assert [c["id"] for c in document["concepts"]] == ["c1", "c2", "c3", "c4"]
    assert document["concepts"][0]["resource_ids"] == []
    assert (document["revision"], document["approved_by"]) == (1, None)
    assert document["authorship"] == "TEAM_WRITTEN"
    assert len(document["concepts_hash"]) == 64


def test_essay_rubric_has_criteria_only(client, admin, db, subjects) -> None:
    version_id = created(client, admin, essay_rubric())
    document = stored(db, version_id)
    assert (document["question_type"], document["concepts"]) == ("ESSAY", [])
    assert document["model_answer"] is None


def test_resource_links_are_stored_as_ids(client, admin, db, subjects) -> None:
    concepts = [concept("c1", resource_ids=["1" * 24])] + [concept(f"c{n}") for n in range(2, 5)]
    version_id = created(client, admin, concept_rubric(concepts=concepts))
    assert stored(db, version_id)["concepts"][0]["resource_ids"] == [ObjectId("1" * 24)]


CAUTION = {"id": "r1", "kind": "NUMERIC_VARIANT", "phrase": "1942"}


@pytest.mark.parametrize(
    ("body", "path"),
    [
        (concept_rubric(concepts=[concept(f"c{n}") for n in range(1, 4)]), "concepts"),
        (concept_rubric(concepts=[concept(f"c{n}") for n in range(1, 10)]), "concepts"),
        (concept_rubric(concepts=[concept("c1")] * 4), "concepts"),
        (concept_rubric(model_answer=None), "model_answer"),
        (
            concept_rubric(concepts=[concept("c1", weight=0)] + [concept(f"c{n}") for n in "234"]),
            "concepts.0.weight",
        ),
        (
            concept_rubric(
                concepts=[concept("c1", aliases=["Same", "same"])]
                + [concept(f"c{n}") for n in "234"]
            ),
            "concepts.0.aliases",
        ),
        (
            concept_rubric(
                concepts=[concept("c1", aliases=[])] + [concept(f"c{n}") for n in "234"]
            ),
            "concepts.0.aliases",
        ),
        (
            concept_rubric(
                concepts=[
                    concept("c1", caution_rules=[CAUTION]),
                    concept("c2", caution_rules=[CAUTION]),
                ]
                + [concept(f"c{n}") for n in "34"]
            ),
            "concepts",
        ),
        (
            concept_rubric(
                concepts=[concept("c1", caution_rules=[{**CAUTION, "kind": "GUESS"}])]
                + [concept(f"c{n}") for n in "234"]
            ),
            "concepts.0.caution_rules.0.kind",
        ),
        (
            concept_rubric(human_criteria=[criterion(anchors={"0": "a", "1": "b"})]),
            "human_criteria.0.anchors",
        ),
        (concept_rubric(human_criteria=[criterion(), criterion()]), "human_criteria"),
        (concept_rubric(source_refs=[]), "source_refs"),
        (concept_rubric(question_type="MCQ"), "question_type"),
        (concept_rubric(status="PUBLISHED"), "status"),
        (concept_rubric(concepts_hash="x"), "concepts_hash"),
        (essay_rubric(concepts=[concept(f"c{n}") for n in range(1, 5)]), "concepts"),
        (essay_rubric(human_criteria=[]), "human_criteria"),
    ],
    ids=[
        "too-few-concepts",
        "too-many-concepts",
        "repeated-concept-ids",
        "no-model-answer",
        "zero-weight",
        "repeated-alias",
        "no-aliases",
        "repeated-caution-rule-id",
        "unknown-caution-kind",
        "missing-anchor",
        "repeated-criterion-ids",
        "no-sources",
        "not-a-rubric-type",
        "client-status",
        "client-hash",
        "essay-with-concepts",
        "essay-without-criteria",
    ],
)
def test_invalid_rubric_is_422(client, admin, subjects, body, path) -> None:
    response = create(client, admin, body)
    assert response.status_code == 422, response.text
    assert path in paths(response)


@pytest.mark.parametrize(
    ("subject_id", "issue"),
    [(GSA_SUBJECT, "subject_not_in_pilot"), (SUBJECT, "unknown_subject")],
)
def test_concept_rubric_needs_a_pilot_subject(client, admin, db, subjects, subject_id, issue):
    response = create(client, admin, concept_rubric(subject_id=subject_id))
    assert response.status_code == 422
    assert response.json()["error"]["fields"] == [{"path": "subject_id", "issue": issue}]
    assert db.rubric_versions.count_documents({}) == 0


# ---- API-47 and API-48 ------------------------------------------------------


def test_list_filters_and_counts(client, admin, subjects) -> None:
    created(client, admin)
    created(client, admin, essay_rubric())
    everything = client.get(RUBRICS).json()
    assert everything["total"] == 2
    essays = client.get(RUBRICS, params={"type": "ESSAY"}).json()
    assert essays["total"] == 1
    item = essays["items"][0]
    assert (item["question_type"], item["concept_count"], item["criterion_count"]) == (
        "ESSAY",
        0,
        5,  # the pilot essay rubric (D55)
    )
    assert item["subject_id"] == ESSAY_SUBJECT
    by_subject = client.get(RUBRICS, params={"subject_id": PA_SUBJECT}).json()
    assert [i["concept_count"] for i in by_subject["items"]] == [4]
    assert client.get(RUBRICS, params={"status": "PUBLISHED"}).json()["total"] == 0
    assert client.get(RUBRICS, params={"type": "MCQ"}).status_code == 422


def test_read_returns_the_whole_version(client, admin, subjects) -> None:
    version_id = created(client, admin)
    response = client.get(f"{RUBRICS}/{version_id}")
    assert response.status_code == 200
    body = response.json()
    assert body["id"] == version_id
    assert body["model_answer"] == "A synthetic model answer."
    assert body["concepts"][0]["aliases"] == ["phrase c1", "other phrase c1"]
    assert body["human_criteria"][0]["anchors"]["2"] == "Clear"
    assert (body["status"], body["revision"], body["authorship"]) == ("DRAFT", 1, "TEAM_WRITTEN")


@pytest.mark.parametrize("version_id", ["0" * 24, "nope"])
def test_read_unknown_is_404(client, admin, version_id) -> None:
    assert client.get(f"{RUBRICS}/{version_id}").status_code == 404


# ---- API-49 -----------------------------------------------------------------


def test_revision_creates_the_next_draft_and_leaves_the_old_one(client, admin, db, subjects):
    first = created(client, admin)
    before = stored(db, first)
    new_concepts = [concept(f"c{n}") for n in range(1, 6)]
    response = revise(client, admin, first, expected_revision=1, concepts=new_concepts)
    assert response.status_code == 200, response.text
    body = response.json()
    assert (body["version"], body["status"]) == (2, "DRAFT")
    new = stored(db, body["id"])
    assert (new["rubric_id"], new["revision"]) == (before["rubric_id"], 1)
    assert len(new["concepts"]) == 5
    assert new["concepts_hash"] != before["concepts_hash"]
    for name in ("title", "model_answer", "human_criteria", "subject_id", "source_refs"):
        assert new[name] == before[name], name
    assert stored(db, first) == before


def test_resource_links_do_not_change_the_hash(client, admin, db, subjects) -> None:
    first = created(client, admin)
    concepts = [concept("c1", resource_ids=["1" * 24])] + [concept(f"c{n}") for n in range(2, 5)]
    new_id = revise(client, admin, first, expected_revision=1, concepts=concepts).json()["id"]
    assert stored(db, new_id)["concepts_hash"] == stored(db, first)["concepts_hash"]


def test_revision_is_validated_like_a_create(client, admin, subjects) -> None:
    first = created(client, admin)
    response = revise(client, admin, first, expected_revision=1, concepts=[concept("c1")])
    assert response.status_code == 422
    assert "concepts" in paths(response)
    response = revise(client, admin, first, expected_revision=1, subject_id=GSA_SUBJECT)
    assert response.status_code == 422
    assert paths(response) == {"subject_id"}


@pytest.mark.parametrize(
    "body",
    [{"expected_revision": 1}, {"expected_revision": 1, "question_type": "ESSAY"}],
    ids=["nothing", "type"],
)
def test_revision_refuses_no_changes_or_a_type_change(client, admin, subjects, body) -> None:
    first = created(client, admin)
    assert revise(client, admin, first, **body).status_code == 422


def test_revision_conflicts(client, admin, subjects) -> None:
    first = created(client, admin)
    assert revise(client, admin, first, expected_revision=7, title="New").status_code == 409
    assert review(client, admin, first, "SUBMIT", 1).status_code == 200
    pending = revise(client, admin, first, expected_revision=2, title="New")
    assert pending.json()["error"]["code"] == "INVALID_TRANSITION"
    assert revise(client, admin, "0" * 24, expected_revision=1, title="New").status_code == 404


def test_only_the_newest_version_can_be_revised(client, admin, subjects) -> None:
    first = created(client, admin)
    assert revise(client, admin, first, expected_revision=1, title="Second").status_code == 200
    again = revise(client, admin, first, expected_revision=1, title="Branch")
    assert again.status_code == 409
    assert again.json()["error"]["message"] == "A newer version of this rubric exists."


# ---- API-32 for rubrics -----------------------------------------------------


def test_approval_records_the_approver(client, admin, db, subjects) -> None:
    version_id = created(client, admin)
    publish(client, admin, version_id)
    document = stored(db, version_id)
    admin_user = db.users.find_one({"email_normalized": "admin@example.test"})
    assert (document["status"], document["revision"]) == ("PUBLISHED", 3)
    assert document["approved_by"] == admin_user["_id"]
    assert document["approved_at"] is not None
    body = client.get(f"{RUBRICS}/{version_id}").json()
    assert body["approved_by"] == str(admin_user["_id"])
    assert db.audit_events.count_documents({"entity_type": "rubric"}) == 2


def test_publishing_a_revision_keeps_the_older_version_published(client, admin, db, subjects):
    """Questions pin one exact rubric version, so v1 stays usable after v2 is approved."""
    first = created(client, admin)
    publish(client, admin, first)
    second = revise(client, admin, first, expected_revision=3, title="Second").json()["id"]
    publish(client, admin, second)
    assert stored(db, first)["status"] == "PUBLISHED"
    assert stored(db, second)["status"] == "PUBLISHED"


def test_an_older_draft_cannot_be_submitted(client, admin, db, subjects) -> None:
    first = created(client, admin)
    assert revise(client, admin, first, expected_revision=1, title="Second").status_code == 200
    response = review(client, admin, first, "SUBMIT", 1)
    assert response.status_code == 409
    assert stored(db, first)["status"] == "DRAFT"


def test_a_published_rubric_can_be_withdrawn(client, admin, db, subjects) -> None:
    version_id = created(client, admin)
    publish(client, admin, version_id)
    response = review(client, admin, version_id, "WITHDRAW", 3, reason="Wrong concepts")
    assert response.status_code == 200
    assert stored(db, version_id)["status"] == "WITHDRAWN"
