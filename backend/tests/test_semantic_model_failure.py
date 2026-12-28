"""A1.10: a feedback model that is switched on but broken must not cost the objective marks.

Before the fix, a failing model made the whole attempt EVALUATION_FAILED after three retries,
so a correct MCQ in the same attempt lost its mark. Now the worker still retries (a passing
glitch heals), and on its last try the written answer gets an honest FEEDBACK_UNAVAILABLE
(reason `model_failed`, mark null, no concepts) while the MCQ mark is committed.
"""

from bson import ObjectId

from app.ai.errors import ModelUnavailableError
from app.services import assessment_engine, assessment_rules, assessment_semantic
from app.services import semantic_evaluation as m05
from app.services.clock import utc_now
from tests.factories.practice import make_question, make_rubric, rubric_version_id
from tests.m05_samples import ScriptedEncoder
from tests.test_assessment_worker import answer, start, stored, submit
from tests.test_semantic_feedback import (
    ANSWER,
    SCORES,
    _catalogue,  # noqa: F401  (autouse: PA subject)
)


def mixed_attempt(client, signed_in, db) -> str:
    """One MCQ answered correctly (1 mark) and one written answer. Submitted."""
    make_rubric(db, 1)
    rubric = ObjectId(rubric_version_id(1))
    ids = [make_question(db, 1), make_question(db, 2, "DESCRIPTIVE", rubric_version_id=rubric)]
    attempt_id = start(client, signed_in, ids)
    answer(client, signed_in, attempt_id, ids[0], 0, selected_option_id="A")
    answer(client, signed_in, attempt_id, ids[1], 1, answer_text=ANSWER)
    submit(client, signed_in, attempt_id)
    return attempt_id


def model_switched_on(monkeypatch) -> None:
    enabled = type("S", (), {"semantic_model_enabled": True})()
    monkeypatch.setattr(assessment_semantic, "get_settings", lambda: enabled)


def cannot_load():
    raise ModelUnavailableError("download failed")


class BreaksWhileRunning:
    """Loads, then fails inside encode (as a torch or memory error would)."""

    model_id = "test/broken"
    max_tokens = 256

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def encode(self, texts):
        raise RuntimeError("CUDA-free CPU run ran out of memory")


def run_until_settled(db, attempt_id: str) -> list[dict]:
    """Run the worker through the three retries and the last try; return each state seen."""
    seen = []
    for _ in range(len(assessment_engine.RETRY_DELAYS) + 1):
        assessment_engine.run_cycle()
        attempt = stored(db, attempt_id)
        seen.append(attempt)
        if attempt["status"] == "SUBMITTED":  # skip the back-off wait
            db.attempts.update_one({"_id": attempt["_id"]}, {"$set": {"lease_until": utc_now()}})
    return seen


def assert_objective_kept_written_unavailable(db, attempt_id: str, error: str) -> None:
    attempt = stored(db, attempt_id)
    assert attempt["status"] == "COMPLETED_PARTIAL"
    assert attempt["overall_mark"] is None  # no total while a written answer has no mark
    assert attempt["evaluation_error"] is None and attempt["mirror_pending"] is False
    items = db.evaluations.find_one({"attempt_id": attempt["_id"]})["result_items"]
    mcq, written = items
    assert (mcq["method"], mcq["item_status"], mcq["mark"]) == ("KEY_MATCH", "MARKED", 1.0)
    assert written["method"] == "SEMANTIC_FEEDBACK"
    assert written["item_status"] == "FEEDBACK_UNAVAILABLE"
    assert written["mark"] is None and written["coverage_index"] is None
    assert written["concepts"] == [] and written["resource_links"] == []
    assert written["feedback"] == [assessment_semantic.MODEL_FAILED_MESSAGE]
    reason = written["assessment"]["reasons"][0]
    assert reason["code"] == "model_failed" and error in reason["detail"]
    assert written["writing_check"]["word_count"] == len(ANSWER.split())


def test_model_that_cannot_load_keeps_the_mcq_mark(client, signed_in, db, monkeypatch) -> None:
    attempt_id = mixed_attempt(client, signed_in, db)
    model_switched_on(monkeypatch)
    monkeypatch.setattr(m05, "get_encoder", cannot_load)
    seen = run_until_settled(db, attempt_id)
    # Three retries first, each recorded, with nothing committed yet ...
    assert [a["status"] for a in seen[:3]] == ["SUBMITTED"] * 3
    assert [a["retry_count"] for a in seen[:3]] == [1, 2, 3]
    assert {a["evaluation_error"] for a in seen[:3]} == {"TransientEvaluationError"}
    # ... then the last try commits the MCQ and an honest "unavailable" written item.
    assert_objective_kept_written_unavailable(db, attempt_id, "ModelUnavailableError")


def test_model_that_breaks_while_running_keeps_the_mcq_mark(
    client, signed_in, db, monkeypatch
) -> None:
    attempt_id = mixed_attempt(client, signed_in, db)
    model_switched_on(monkeypatch)
    monkeypatch.setattr(m05, "get_encoder", BreaksWhileRunning)
    seen = run_until_settled(db, attempt_id)
    assert seen[0]["status"] == "SUBMITTED"  # retried first, not failed and not committed
    assert seen[0]["evaluation_error"] == "TransientEvaluationError"
    assert_objective_kept_written_unavailable(db, attempt_id, "RuntimeError")


def test_model_back_on_a_retry_gives_full_feedback(client, signed_in, db, monkeypatch) -> None:
    attempt_id = mixed_attempt(client, signed_in, db)
    model_switched_on(monkeypatch)
    monkeypatch.setattr(m05, "get_encoder", cannot_load)
    assessment_engine.run_cycle()
    assert stored(db, attempt_id)["status"] == "SUBMITTED"
    body = db.rubric_versions.find_one({"_id": ObjectId(rubric_version_id(1))})
    encoder = ScriptedEncoder(body, SCORES)
    monkeypatch.setattr(m05, "get_encoder", lambda: encoder)
    db.attempts.update_one({"_id": ObjectId(attempt_id)}, {"$set": {"lease_until": utc_now()}})
    assessment_engine.run_cycle()
    items = db.evaluations.find_one({"attempt_id": ObjectId(attempt_id)})["result_items"]
    assert items[0]["mark"] == 1.0
    assert items[1]["item_status"] == "FEEDBACK_READY" and items[1]["mark"] is None


def test_results_route_shows_the_unavailable_written_answer(
    client, signed_in, db, monkeypatch
) -> None:
    attempt_id = mixed_attempt(client, signed_in, db)
    model_switched_on(monkeypatch)
    monkeypatch.setattr(m05, "get_encoder", cannot_load)
    run_until_settled(db, attempt_id)
    body = client.get(f"/api/v1/attempts/{attempt_id}/results").json()
    assert body["status"] == "COMPLETED_PARTIAL" and body["overall_mark"] is None
    mcq, written = body["items"]
    assert mcq["mark"] == 1.0
    assert written["item_status"] == "FEEDBACK_UNAVAILABLE" and written["mark"] is None
    assert written["method"] == "WRITTEN" and "reviewer" in written["next_step"]
    assert "assessment" not in written and written["passages"] == []


def test_database_failure_on_the_last_try_still_fails_the_attempt(
    client, signed_in, db, monkeypatch
) -> None:
    """Only a model failure is softened; anything else keeps the old EVALUATION_FAILED path."""
    attempt_id = mixed_attempt(client, signed_in, db)

    def boom(*_args):
        raise assessment_rules.TransientEvaluationError("database down")

    monkeypatch.setattr(assessment_rules, "grade_attempt", boom)
    seen = run_until_settled(db, attempt_id)
    assert seen[-1]["status"] == "EVALUATION_FAILED"
    assert db.evaluations.count_documents({"attempt_id": ObjectId(attempt_id)}) == 0


def test_hook_raises_before_the_last_try_and_never_returns_a_zero(db, monkeypatch) -> None:
    model_switched_on(monkeypatch)
    monkeypatch.setattr(m05, "get_encoder", BreaksWhileRunning)
    make_rubric(db, 1)
    rubric = db.rubric_versions.find_one({"_id": ObjectId(rubric_version_id(1))})
    snapshot = {"rubric_state": "OK", "rubric": rubric, "subject_id": db.subjects.find_one()["_id"]}
    item = {"mark": None, "concepts": [], "feedback": [], "resource_links": []}
    try:
        assessment_semantic.evaluate(snapshot, ANSWER, item)
    except assessment_rules.TransientEvaluationError as exc:
        assert "RuntimeError" in str(exc)
    else:
        raise AssertionError("a broken model must be retried, not hidden")
    last = assessment_semantic.evaluate(snapshot, ANSWER, item, final_try=True)
    assert last["item_status"] == "FEEDBACK_UNAVAILABLE" and last["mark"] is None
