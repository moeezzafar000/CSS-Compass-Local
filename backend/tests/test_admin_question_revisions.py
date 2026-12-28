import pytest
from bson import ObjectId

from app.repositories import question_versions
from tests.content_samples import QUESTIONS, mcq, seed_catalogue, written


@pytest.fixture(autouse=True)
def _sample_catalogue(db) -> None:
    """D55: publishing checks the subject, topic and source the sample bodies name."""
    seed_catalogue(db)


def create(client, headers, body=None) -> str:
    response = client.post(QUESTIONS, json=body or mcq(), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def revise(client, headers, version_id, **body):
    return client.patch(f"{QUESTIONS}/{version_id}", json=body, headers=headers)


def review(client, headers, version_id, decision, revision, **extra):
    url = f"/api/v1/admin/content/question/{version_id}/review"
    body = {"decision": decision, "expected_revision": revision, **extra}
    return client.post(url, json=body, headers=headers)


def publish(client, headers, version_id) -> None:
    assert review(client, headers, version_id, "SUBMIT", 1).status_code == 200
    assert review(client, headers, version_id, "APPROVE", 2).status_code == 200


def stored(db, version_id) -> dict:
    return db.question_versions.find_one({"_id": ObjectId(version_id)})


def test_revision_creates_the_next_draft_and_leaves_the_old_one(client, admin, db) -> None:
    first = create(client, admin)
    before = stored(db, first)
    response = revise(client, admin, first, expected_revision=1, prompt="Better question?")
    assert response.status_code == 200
    body = response.json()
    assert (body["version"], body["status"]) == (2, "DRAFT")
    assert body["id"] != first
    new = stored(db, body["id"])
    assert new["prompt"] == "Better question?"
    assert (new["question_id"], new["revision"]) == (before["question_id"], 1)
    for name in ("type", "options", "key", "subject_id", "topic_ids", "source_id", "max_mark"):
        assert new[name] == before[name], name
    assert stored(db, first) == before


@pytest.mark.parametrize(
    ("original", "changes"),
    [
        (written("ESSAY", word_limit=900), {"max_mark": 40}),
        (written("DESCRIPTIVE", word_limit=200), {"word_limit": None}),
        (
            {**written("SHORT"), "key": {"accepted_answers": ["1947"]}},
            {"key": {"accepted_answers": ["1947", "Nineteen forty-seven"]}},
        ),
    ],
    ids=["essay", "clear-word-limit", "short"],
)
def test_other_types_can_be_revised(client, admin, db, original, changes) -> None:
    if original["type"] == "SHORT":
        original.pop("rubric_version_id")
    first = create(client, admin, original)
    response = revise(client, admin, first, expected_revision=1, **changes)
    assert response.status_code == 200, response.text
    new = stored(db, response.json()["id"])
    for name, value in changes.items():
        assert new[name] == value


def test_generated_flag_is_carried_over(client, admin, db) -> None:
    first = create(client, admin)
    db.question_versions.update_one({}, {"$set": {"generated": True}})
    new_id = revise(client, admin, first, expected_revision=1, prompt="Again?").json()["id"]
    assert stored(db, new_id)["generated"] is True


@pytest.mark.parametrize(
    ("changes", "path"),
    [
        ({"key": {"option_id": "z"}}, "MCQ.key"),
        ({"options": [{"id": "c", "text": "x"}, {"id": "d", "text": "y"}]}, "MCQ.key"),
        ({"prompt": None}, "MCQ.prompt"),
        ({"max_mark": 0}, "MCQ.max_mark"),
        ({"word_limit": 10}, "MCQ.word_limit"),
        ({"type": "ESSAY"}, "type"),
        ({"status": "PUBLISHED"}, "status"),
        ({"version": 9}, "version"),
        ({}, "body"),
    ],
)
def test_the_merged_question_must_be_valid(client, admin, db, changes, path) -> None:
    first = create(client, admin)
    response = revise(client, admin, first, expected_revision=1, **changes)
    assert response.status_code == 422
    assert path in [f["path"] for f in response.json()["error"]["fields"]]
    assert db.question_versions.count_documents({}) == 1


def assert_conflict(response, code="REVISION_CONFLICT") -> None:
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == code


def test_stale_revision_is_409(client, admin) -> None:
    first = create(client, admin)
    assert_conflict(revise(client, admin, first, expected_revision=5, prompt="x"))


def test_only_the_latest_version_can_be_revised(client, admin, db) -> None:
    first = create(client, admin)
    assert revise(client, admin, first, expected_revision=1, prompt="v2").status_code == 200
    assert_conflict(revise(client, admin, first, expected_revision=1, prompt="again"))
    assert db.question_versions.count_documents({}) == 2


def test_losing_a_simultaneous_revision_is_409(client, admin, db, monkeypatch) -> None:
    first = create(client, admin)
    assert revise(client, admin, first, expected_revision=1, prompt="winner").status_code == 200
    # The loser checked "latest" before the winner wrote; only the unique index can stop it.
    monkeypatch.setattr(question_versions, "latest_version", lambda _: 1)
    assert_conflict(revise(client, admin, first, expected_revision=1, prompt="loser"))
    assert db.question_versions.count_documents({}) == 2


def test_cannot_revise_while_under_review(client, admin) -> None:
    first = create(client, admin)
    review(client, admin, first, "SUBMIT", 1)
    response = revise(client, admin, first, expected_revision=2, prompt="x")
    assert_conflict(response, "INVALID_TRANSITION")


@pytest.mark.parametrize("status", ["REJECTED", "PUBLISHED", "WITHDRAWN"])
def test_other_statuses_can_be_revised(client, admin, db, status) -> None:
    first = create(client, admin)
    db.question_versions.update_one({}, {"$set": {"status": status}})
    assert revise(client, admin, first, expected_revision=1, prompt="x").status_code == 200
    assert stored(db, first)["status"] == status


@pytest.mark.parametrize("version_id", ["0" * 24, "not-an-id"])
def test_revise_unknown_question_is_404(client, admin, version_id) -> None:
    assert revise(client, admin, version_id, expected_revision=1, prompt="x").status_code == 404


def test_approving_a_new_version_withdraws_the_old_one(client, admin, db) -> None:
    first = create(client, admin)
    publish(client, admin, first)
    unrelated = create(client, admin)
    publish(client, admin, unrelated)
    second = revise(client, admin, first, expected_revision=3, prompt="v2").json()["id"]
    assert stored(db, first)["status"] == "PUBLISHED"  # stays live until v2 is approved
    review(client, admin, second, "SUBMIT", 1)
    assert stored(db, first)["status"] == "PUBLISHED"

    assert review(client, admin, second, "APPROVE", 2).status_code == 200

    assert stored(db, second)["status"] == "PUBLISHED"
    assert (stored(db, first)["status"], stored(db, first)["revision"]) == ("WITHDRAWN", 4)
    assert stored(db, unrelated)["status"] == "PUBLISHED"
    event = db.audit_events.find_one({"entity_id": ObjectId(first), "action": "WITHDRAW"})
    assert (event["reason"], event["revision"]) == ("superseded by version 2", 4)


def test_rejecting_a_new_version_keeps_the_old_one_live(client, admin, db) -> None:
    first = create(client, admin)
    publish(client, admin, first)
    second = revise(client, admin, first, expected_revision=3, prompt="v2").json()["id"]
    review(client, admin, second, "SUBMIT", 1)
    assert review(client, admin, second, "REJECT", 2, reason="No").status_code == 200
    assert stored(db, first)["status"] == "PUBLISHED"


@pytest.mark.parametrize(
    ("status", "decision"), [("DRAFT", "SUBMIT"), ("PENDING_REVIEW", "APPROVE")]
)
def test_a_superseded_version_cannot_move_forward(client, admin, db, status, decision) -> None:
    first = create(client, admin)
    revise(client, admin, first, expected_revision=1, prompt="v2")
    db.question_versions.update_one({"_id": ObjectId(first)}, {"$set": {"status": status}})
    assert_conflict(review(client, admin, first, decision, 1))
    assert stored(db, first)["status"] == status


def test_a_superseded_published_version_can_still_be_withdrawn(client, admin) -> None:
    first = create(client, admin)
    publish(client, admin, first)
    revise(client, admin, first, expected_revision=3, prompt="v2")
    assert review(client, admin, first, "WITHDRAW", 3, reason="Wrong key").status_code == 200
