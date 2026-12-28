"""A1.14: an optional explanation on an MCQ key, shown only in the marked results."""

import json
from collections.abc import Iterator

import pytest
from bson import ObjectId

from app.services import assessment_engine
from tests.content_samples import QUESTIONS, SOURCE, TOPIC, mcq, written
from tests.factories.learning import SUBJECT, make_subject
from tests.factories.practice import make_question
from tests.test_admin_question_revisions import create, publish, revise, stored
from tests.test_assessment_worker import ATTEMPTS, answer, start, submit

WHY = "Synthetic reason: the second option is the one the made-up text names."
KEY = {"option_id": "b", "explanation": WHY}


@pytest.fixture(autouse=True)
def _catalogue(db) -> Iterator[None]:
    for name in ("subjects", "topics", "worker_state"):
        db.drop_collection(name)
    make_subject(db)
    # D55: publishing checks the sample topic and source, so they must exist for this subject.
    db.topics.insert_one(
        {
            "_id": ObjectId(TOPIC),
            "subject_id": ObjectId(SUBJECT),
            "parent_id": None,
            "code": "SAMPLE-1",
            "name": "Sample topic",
            "syllabus_version": "2026",
            "display_order": 1,
            "available_content_count": 0,
        }
    )
    db.sources.update_one(
        {"_id": ObjectId(SOURCE)},
        {"$setOnInsert": {"publisher": "Test", "title": "Test"}},
        upsert=True,
    )
    yield
    db.drop_collection("worker_state")


# ---- schema and admin routes -------------------------------------------------------------


def test_the_explanation_is_stored_with_the_key(client, admin, db) -> None:
    version_id = create(client, admin, mcq(key=KEY))
    assert stored(db, version_id)["key"] == KEY
    detail = client.get(f"{QUESTIONS}/{version_id}").json()
    assert detail["key"] == KEY


def test_an_mcq_without_one_keeps_its_exact_earlier_shape(client, admin, db) -> None:
    for body in (mcq(), mcq(key={"option_id": "b", "explanation": None})):
        assert "explanation" not in stored(db, create(client, admin, body))["key"]


@pytest.mark.parametrize(
    "explanation", ["", "   ", "x" * 2001, 7, ["a"]], ids=["empty", "blank", "long", "int", "list"]
)
def test_a_blank_long_or_wrong_typed_explanation_is_422(client, admin, db, explanation) -> None:
    response = client.post(
        QUESTIONS, json=mcq(key={"option_id": "b", "explanation": explanation}), headers=admin
    )
    assert response.status_code == 422
    assert db.question_versions.count_documents({}) == 0


def test_the_field_is_trimmed_and_the_longest_allowed_is_accepted(client, admin, db) -> None:
    padded = create(client, admin, mcq(key={"option_id": "b", "explanation": f"  {WHY}\n"}))
    assert stored(db, padded)["key"]["explanation"] == WHY
    longest = create(client, admin, mcq(key={"option_id": "a", "explanation": "y" * 2000}))
    assert len(stored(db, longest)["key"]["explanation"]) == 2000


@pytest.mark.parametrize(
    "body",
    [
        {**written("SHORT"), "key": {"accepted_answers": ["1947"], "explanation": "no"}},
        written("DESCRIPTIVE", key={"explanation": "no"}),
    ],
    ids=["short", "descriptive"],
)
def test_only_an_mcq_takes_an_explanation(client, admin, db, body) -> None:
    if body["type"] == "SHORT":
        del body["rubric_version_id"]
    assert client.post(QUESTIONS, json=body, headers=admin).status_code == 422
    assert db.question_versions.count_documents({}) == 0


def test_revising_keeps_the_explanation_unless_the_key_changes(client, admin, db) -> None:
    first = create(client, admin, mcq(key=KEY))
    kept = revise(client, admin, first, expected_revision=1, prompt="Better question?").json()
    assert stored(db, kept["id"])["key"] == KEY

    edited = revise(
        client,
        admin,
        kept["id"],
        expected_revision=1,
        key={"option_id": "b", "explanation": "A better reason."},
    ).json()
    assert edited["version"] == 3
    assert stored(db, edited["id"])["key"]["explanation"] == "A better reason."
    # Earlier versions are immutable (FR-063).
    assert stored(db, first)["key"] == KEY and stored(db, kept["id"])["key"] == KEY

    plain = {"option_id": "b"}
    removed = revise(client, admin, edited["id"], expected_revision=1, key=plain).json()
    assert stored(db, removed["id"])["key"] == {"option_id": "b"}


def test_an_explanation_cannot_name_a_missing_option(client, admin) -> None:
    body = mcq(key={"option_id": "z", "explanation": WHY})
    assert client.post(QUESTIONS, json=body, headers=admin).status_code == 422


# ---- the student side --------------------------------------------------------------------


def _walk(value, found: list[str]) -> None:
    """Every key name and string in a JSON body, so a leak cannot hide in a new field."""
    if isinstance(value, dict):
        for name, item in value.items():
            found.append(name)
            _walk(item, found)
    elif isinstance(value, list):
        for item in value:
            _walk(item, found)
    elif isinstance(value, str):
        found.append(value)


def assert_no_key_or_explanation(response) -> None:
    assert response.status_code == 200, response.text
    seen: list[str] = []
    _walk(response.json(), seen)
    assert "explanation" not in seen and "key" not in seen and "correct_option_id" not in seen
    assert not any(WHY in text for text in seen)


@pytest.fixture
def published(client, admin) -> str:
    """The stable id of a published MCQ whose key (A) carries an explanation."""
    body = mcq(subject_id=SUBJECT, key={"option_id": "a", "explanation": WHY})
    version_id = create(client, admin, body)
    publish(client, admin, version_id)
    return client.get(f"{QUESTIONS}/{version_id}").json()["question_id"]


@pytest.fixture
def student(client, register, login, published) -> dict[str, str]:
    client.cookies.clear()
    assert register(email="student@example.test").status_code == 201
    return {"X-CSRF-Token": login(email="student@example.test").json()["csrf_token"]}


def test_nothing_before_the_attempt_closes_carries_a_key_or_an_explanation(
    client, db, student, published
) -> None:
    attempt_id = start_in(client, student, published)
    assert_no_key_or_explanation(client.get(f"{ATTEMPTS}/{attempt_id}"))
    saved = client.put(
        f"{ATTEMPTS}/{attempt_id}/responses/{published}",
        json={"selected_option_id": "b", "expected_revision": 0},
        headers=student,
    )
    assert_no_key_or_explanation(saved)
    assert_no_key_or_explanation(client.get(f"{ATTEMPTS}/{attempt_id}/results"))
    assert_no_key_or_explanation(client.get("/api/v1/me/attempts"))

    submit(client, student, attempt_id)  # submitted, not yet marked
    assert_no_key_or_explanation(client.get(f"{ATTEMPTS}/{attempt_id}"))
    assert_no_key_or_explanation(client.get(f"{ATTEMPTS}/{attempt_id}/results"))
    assert_no_key_or_explanation(client.get("/api/v1/me/attempts"))


def start_in(client, csrf, question_id: str) -> str:
    return start(client, csrf, [question_id])


def test_the_marked_results_show_the_explanation_whether_right_or_wrong(
    client, db, student, published
) -> None:
    attempt_id = start_in(client, student, published)
    answer(client, student, attempt_id, published, 0, selected_option_id="b")  # wrong
    submit(client, student, attempt_id)
    assessment_engine.run_cycle()
    body = client.get(f"{ATTEMPTS}/{attempt_id}/results").json()
    (item,) = body["items"]
    assert item["mark"] == 0.0 and item["correct_option_id"] == "a"
    assert item["explanation"] == WHY


def test_a_later_edit_does_not_change_an_attempt_already_started(
    client, db, student, published
) -> None:
    attempt_id = start_in(client, student, published)
    snapshot = stored_attempt(db, attempt_id)["snapshots"][0]
    assert snapshot["key"]["explanation"] == WHY
    db.question_versions.update_many({}, {"$set": {"key.explanation": "Edited afterwards."}})
    answer(client, student, attempt_id, published, 0, selected_option_id="a")
    submit(client, student, attempt_id)
    assessment_engine.run_cycle()
    (item,) = client.get(f"{ATTEMPTS}/{attempt_id}/results").json()["items"]
    assert item["explanation"] == WHY and item["mark"] == 1.0


def stored_attempt(db, attempt_id: str) -> dict:
    return db.attempts.find_one({"_id": ObjectId(attempt_id)})


def test_an_old_snapshot_and_a_question_without_one_still_read(client, db, signed_in) -> None:
    ids = [make_question(db, 1), make_question(db, 2, "SHORT")]
    attempt_id = start(client, signed_in, ids)
    assert "explanation" not in stored_attempt(db, attempt_id)["snapshots"][0]["key"]
    answer(client, signed_in, attempt_id, ids[0], 0, selected_option_id="A")
    submit(client, signed_in, attempt_id)
    assessment_engine.run_cycle()
    mcq_item, short_item = client.get(f"{ATTEMPTS}/{attempt_id}/results").json()["items"]
    assert mcq_item["explanation"] is None and "explanation" not in short_item
    assert mcq_item["mark"] == 1.0


def test_the_response_never_invents_an_explanation_for_other_types(client, db, signed_in) -> None:
    ids = [make_question(db, 1, "SHORT", key={"accepted_answers": ["x"]})]
    attempt_id = start(client, signed_in, ids)
    # A stray field on a non-MCQ key is never shown.
    db.attempts.update_one(
        {"_id": ObjectId(attempt_id)}, {"$set": {"snapshots.0.key.explanation": WHY}}
    )
    answer(client, signed_in, attempt_id, ids[0], 0, answer_text="x")
    submit(client, signed_in, attempt_id)
    assessment_engine.run_cycle()
    (item,) = client.get(f"{ATTEMPTS}/{attempt_id}/results").json()["items"]
    assert "explanation" not in item and WHY not in json.dumps(item)
