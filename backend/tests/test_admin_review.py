import pytest
from bson import ObjectId

from tests.content_samples import MATERIALS, QUESTIONS, SOURCE, material, mcq, seed_catalogue

DECISIONS = ["SUBMIT", "APPROVE", "REJECT", "WITHDRAW", "RESTORE"]
VALID = {
    "DRAFT": {"SUBMIT"},
    "PENDING_REVIEW": {"APPROVE", "REJECT"},
    "PUBLISHED": {"WITHDRAW"},
    "REJECTED": set(),
    "WITHDRAWN": {"RESTORE"},
}


@pytest.fixture(autouse=True)
def _sample_catalogue(db) -> None:
    """D55: publishing checks the subject, topic and source the sample bodies name."""
    seed_catalogue(db)


def review(client, headers, kind, item_id, decision, revision, **extra):
    body = {"decision": decision, "expected_revision": revision, **extra}
    return client.post(f"/api/v1/admin/content/{kind}/{item_id}/review", json=body, headers=headers)


@pytest.fixture(params=["resource", "question"])
def draft(request, client, admin, db) -> tuple[str, str]:
    db.sources.replace_one({"_id": ObjectId(SOURCE)}, {"publisher": "Test"}, upsert=True)
    url, body = (MATERIALS, material()) if request.param == "resource" else (QUESTIONS, mcq())
    response = client.post(url, json=body, headers=admin)
    assert response.status_code == 201
    return request.param, response.json()["id"]


def collection(db, kind):
    return db.resources if kind == "resource" else db.question_versions


def test_publish_then_withdraw_with_an_audit_trail(client, admin, db, draft) -> None:
    kind, item_id = draft
    steps = [("SUBMIT", "PENDING_REVIEW", None), ("APPROVE", "PUBLISHED", None)]
    steps.append(("WITHDRAW", "WITHDRAWN", "Out of date"))
    for revision, (decision, status, reason) in enumerate(steps, start=1):
        extra = {"reason": reason} if reason else {}
        response = review(client, admin, kind, item_id, decision, revision, **extra)
        assert response.json() == {"id": item_id, "status": status, "revision": revision + 1}

    admin_id = db.users.find_one({"role": "ADMIN"})["_id"]
    stored = collection(db, kind).find_one()
    if kind == "resource":
        assert stored["reviewer_id"] == admin_id
        assert stored["published_at"]
    events = list(db.audit_events.find({"entity_id": ObjectId(item_id)}).sort("revision", 1))
    assert [e["action"] for e in events] == ["SUBMIT", "APPROVE", "WITHDRAW"]
    assert events[-1]["reason"] == "Out of date"
    assert {(e["actor_id"], e["entity_type"]) for e in events} == {(admin_id, kind)}


def test_reject_records_the_reason(client, admin, db, draft) -> None:
    kind, item_id = draft
    review(client, admin, kind, item_id, "SUBMIT", 1)
    response = review(client, admin, kind, item_id, "REJECT", 2, reason="Needs a source")
    assert response.json()["status"] == "REJECTED"
    assert db.audit_events.find_one({"action": "REJECT"})["reason"] == "Needs a source"
    assert collection(db, kind).find_one().get("published_at") is None


@pytest.mark.parametrize("status", list(VALID))
def test_invalid_transitions_are_409(client, admin, db, draft, status) -> None:
    kind, item_id = draft
    collection(db, kind).update_one({}, {"$set": {"status": status}})
    for decision in set(DECISIONS) - VALID[status]:
        response = review(client, admin, kind, item_id, decision, 1, reason="x")
        assert response.status_code == 409, decision
        assert response.json()["error"]["code"] == "INVALID_TRANSITION"
    assert collection(db, kind).find_one()["revision"] == 1
    assert db.audit_events.count_documents({}) == 0


def test_stale_revision_is_409(client, admin, db, draft) -> None:
    kind, item_id = draft
    assert review(client, admin, kind, item_id, "SUBMIT", 1).status_code == 200
    response = review(client, admin, kind, item_id, "APPROVE", 1)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REVISION_CONFLICT"
    assert collection(db, kind).find_one()["status"] == "PENDING_REVIEW"


@pytest.mark.parametrize("decision", ["REJECT", "WITHDRAW"])
@pytest.mark.parametrize("extra", [{}, {"reason": None}, {"reason": "  "}])
def test_taking_down_needs_a_reason(client, admin, draft, decision, extra) -> None:
    kind, item_id = draft
    response = review(client, admin, kind, item_id, decision, 1, **extra)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["path"] == "reason"


@pytest.mark.parametrize(
    ("kind", "item_id"),
    [("resource", "0" * 24), ("question", "nope"), ("rubric", "0" * 24)],
)
def test_unknown_item_or_rubric_is_404(client, admin, kind, item_id) -> None:
    response = review(client, admin, kind, item_id, "SUBMIT", 1)
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_unknown_type_or_extra_field_is_422(client, admin) -> None:
    assert review(client, admin, "video", "0" * 24, "SUBMIT", 1).status_code == 422
    response = review(client, admin, "resource", "0" * 24, "SUBMIT", 1, status="PUBLISHED")
    assert response.status_code == 422


def test_withdrawn_item_can_be_restored_but_stays_hidden_until_approved(
    client, admin, db, draft
) -> None:
    """BR-02: withdrawal is reversible; restoring gives a DRAFT that needs approval again."""
    kind, item_id = draft
    for revision, decision in enumerate(["SUBMIT", "APPROVE"], start=1):
        assert review(client, admin, kind, item_id, decision, revision).status_code == 200
    reason = {"reason": "Out of date"}
    assert review(client, admin, kind, item_id, "WITHDRAW", 3, **reason).status_code == 200

    no_reason = review(client, admin, kind, item_id, "RESTORE", 4)
    assert no_reason.status_code == 422
    restored = review(client, admin, kind, item_id, "RESTORE", 4, reason="Withdrawn by mistake")
    assert restored.json() == {"id": item_id, "status": "DRAFT", "revision": 5}
    stored = collection(db, kind).find_one()
    assert stored["status"] == "DRAFT"
    if kind == "resource":
        assert stored["published_at"] is None and stored["reviewer_id"] is None
        assert client.get(f"/api/v1/materials/{item_id}", headers=admin).status_code == 404

    # Not live until it goes through review again.
    assert review(client, admin, kind, item_id, "APPROVE", 5).status_code == 409
    assert review(client, admin, kind, item_id, "SUBMIT", 5).status_code == 200
    assert review(client, admin, kind, item_id, "APPROVE", 6).json()["status"] == "PUBLISHED"
    actions = [e["action"] for e in db.audit_events.find({}).sort("revision", 1)]
    assert actions == ["SUBMIT", "APPROVE", "WITHDRAW", "RESTORE", "SUBMIT", "APPROVE"]
