"""M09 API-18: GET /attempts/{id}/results."""

from collections.abc import Iterator

import pytest
from bson import ObjectId

from app.services import assessment_engine, evidence
from tests.factories.learning import make_subject
from tests.factories.practice import make_question
from tests.test_assessment_worker import answer, start, submit


@pytest.fixture(autouse=True)
def _catalogue(db) -> Iterator[None]:
    for name in ("subjects", "topics", "worker_state"):
        db.drop_collection(name)
    make_subject(db)
    yield
    db.drop_collection("worker_state")


def results(client, attempt_id: str):
    return client.get(f"/api/v1/attempts/{attempt_id}/results")


@pytest.fixture
def attempt(client, signed_in, db) -> dict:
    ids = [make_question(db, 1), make_question(db, 2, "SHORT")]
    attempt_id = start(client, signed_in, ids)
    answer(client, signed_in, attempt_id, ids[0], 0, selected_option_id="B")
    return {"id": attempt_id, "ids": ids, "csrf": signed_in}


def test_open_and_submitted_attempts_have_no_items(client, attempt) -> None:
    body = results(client, attempt["id"]).json()
    assert body["status"] == "IN_PROGRESS" and body["items"] == []
    submit(client, attempt["csrf"], attempt["id"])
    body = results(client, attempt["id"]).json()
    assert body["status"] == "SUBMITTED" and body["items"] == []
    assert body["overall_mark"] is None and "evaluation_revision" not in body
    assert body["max_mark"] == 6.0


def test_marked_results_show_mcq_solution_and_hide_short_keys(client, attempt) -> None:
    submit(client, attempt["csrf"], attempt["id"])
    assessment_engine.run_cycle()
    response = results(client, attempt["id"])
    assert response.status_code == 200
    body = response.json()
    assert body["status"] == "COMPLETED" and "evaluation_revision" not in body
    assert body["overall_mark"] == 0.0 and body["max_mark"] == 6.0
    mcq, short = body["items"]
    assert mcq["selected_option_id"] == "B" and mcq["correct_option_id"] == "A"
    assert mcq["mark"] == 0.0 and mcq["options"] and mcq["prompt"]
    assert short["mark"] == 0.0 and "accepted_answers" not in short
    assert short["answer_text"] is None


def test_marks_feed_the_m04_evidence_loader(client, db, attempt) -> None:
    submit(client, attempt["csrf"], attempt["id"])
    assessment_engine.run_cycle()
    user_id = db.attempts.find_one({"_id": ObjectId(attempt["id"])})["user_id"]
    items = evidence.load_scored_items(user_id)
    assert sorted((i.question_type, i.mark) for i in items) == [("MCQ", 0.0), ("SHORT", 0.0)]


def test_unmatched_short_answer_is_held_for_review_not_zero(client, db, signed_in) -> None:
    """A1.2 regression (A0 audit): "M. A. Jinnah" against "Muhammad Ali Jinnah" was 0."""
    key = {"accepted_answers": ["Muhammad Ali Jinnah"]}
    ids = [make_question(db, 1), make_question(db, 2, "SHORT", key=key)]
    attempt_id = start(client, signed_in, ids)
    answer(client, signed_in, attempt_id, ids[0], 0, selected_option_id="A")
    answer(client, signed_in, attempt_id, ids[1], 1, answer_text="M. A. Jinnah")
    submit(client, signed_in, attempt_id)
    assessment_engine.run_cycle()

    body = results(client, attempt_id).json()
    assert body["status"] == "COMPLETED_PARTIAL" and body["overall_mark"] is None
    mcq, short = body["items"]
    assert mcq["mark"] == 1.0
    assert short["mark"] is None and short["item_status"] == "NEEDS_REVIEW"
    assert short["answer_text"] == "M. A. Jinnah"
    assert "accepted_answers" not in short and short["feedback"]
    # Not a zero anywhere downstream: M04's loader skips it rather than scoring it 0.
    user_id = db.attempts.find_one({"_id": ObjectId(attempt_id)})["user_id"]
    loaded = evidence.load_scored_items(user_id)
    assert [(i.question_type, i.mark) for i in loaded] == [("MCQ", 1.0)]


def test_close_decimal_within_a_declared_tolerance_is_marked_end_to_end(
    client, db, signed_in
) -> None:
    """A1.12 (issue 44): 3.14 against 3.1416 was 0. With a declared tolerance of 0.01 it
    gets the mark; the tolerance is frozen with the attempt and hidden from the student."""
    key = {"accepted_answers": ["3.1416"], "tolerance": 0.01}
    ids = [make_question(db, 1, "SHORT", key=key), make_question(db, 2, "SHORT", key=key)]
    attempt_id = start(client, signed_in, ids)
    # A later edit of the question must not change this attempt (BR-05).
    db.question_versions.update_many({}, {"$set": {"key.tolerance": 0.5}})
    answer(client, signed_in, attempt_id, ids[0], 0, answer_text="3.14")
    answer(client, signed_in, attempt_id, ids[1], 1, answer_text="3.1")
    submit(client, signed_in, attempt_id)
    assessment_engine.run_cycle()

    body = results(client, attempt_id).json()
    close, far = body["items"]
    assert body["status"] == "COMPLETED" and body["overall_mark"] == close["max_mark"]
    assert close["mark"] == close["max_mark"] and "tolerance" not in close
    assert "3.1416" not in str(close) and "accepted_answers" not in far
    assert far["mark"] == 0.0 and far["item_status"] == "MARKED"
    stored = db.evaluations.find_one({"attempt_id": ObjectId(attempt_id)})
    assert stored["engine_version"] == "m09-formative-1"


def test_someone_elses_attempt_is_404(client, attempt, register, login) -> None:
    client.cookies.clear()
    assert register(email="other@example.test").status_code == 201
    assert login(email="other@example.test").status_code == 200
    assert results(client, attempt["id"]).status_code == 404
    assert results(client, "not-an-id").status_code == 404


def test_signed_out_is_401(client, attempt) -> None:
    client.cookies.clear()
    assert results(client, attempt["id"]).status_code == 401
