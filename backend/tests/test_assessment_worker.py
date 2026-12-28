"""M09: the polling worker marks submitted attempts (claim, commit, mirror, retry)."""

from collections.abc import Iterator
from datetime import timedelta

import pytest
from bson import ObjectId

from app.repositories import attempts as attempts_repo
from app.repositories import worker_state
from app.services import assessment_engine, assessment_rules
from app.services.clock import utc_now
from tests.factories.learning import SUBJECT, make_subject
from tests.factories.practice import make_question, make_rubric, rubric_version_id

ATTEMPTS = "/api/v1/attempts"


@pytest.fixture(autouse=True)
def _catalogue(db) -> Iterator[None]:
    for name in ("subjects", "topics", "worker_state"):
        db.drop_collection(name)
    make_subject(db)
    yield
    db.drop_collection("worker_state")  # the heartbeat must not leak into test_health_ready


def start(client, csrf, ids: list[str]) -> str:
    body = {"mode": "QUESTION_BANK", "subject_id": SUBJECT, "question_ids": ids}
    response = client.post(ATTEMPTS, json=body, headers=csrf)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def answer(client, csrf, attempt_id: str, qid: str, revision: int, **body) -> None:
    url = f"{ATTEMPTS}/{attempt_id}/responses/{qid}"
    response = client.put(url, json={**body, "expected_revision": revision}, headers=csrf)
    assert response.status_code == 200, response.text


def submit(client, csrf, attempt_id: str) -> None:
    assert client.post(f"{ATTEMPTS}/{attempt_id}/submit", headers=csrf).status_code == 202


def stored(db, attempt_id: str) -> dict:
    return db.attempts.find_one({"_id": ObjectId(attempt_id)})


@pytest.fixture
def mcq_attempt(client, signed_in, db) -> str:
    """Two MCQs (1 mark each, key A): one right, one wrong. Submitted."""
    ids = [make_question(db, 1), make_question(db, 2)]
    attempt_id = start(client, signed_in, ids)
    answer(client, signed_in, attempt_id, ids[0], 0, selected_option_id="A")
    answer(client, signed_in, attempt_id, ids[1], 1, selected_option_id="B")
    submit(client, signed_in, attempt_id)
    return attempt_id


def test_objective_attempt_is_completed_with_a_total(db, mcq_attempt) -> None:
    report = assessment_engine.run_cycle()
    assert report.marked == 1
    attempt = stored(db, mcq_attempt)
    assert attempt["status"] == "COMPLETED" and attempt["overall_mark"] == 1.0
    assert attempt["evaluation_revision"] == 1
    assert attempt["mirror_pending"] is False and attempt["pending_evaluation"] is None
    assert attempt["lease_token"] is None
    evaluation = db.evaluations.find_one({"attempt_id": attempt["_id"]})
    assert evaluation["revision"] == 1 and evaluation["user_id"] == attempt["user_id"]
    assert [i["mark"] for i in evaluation["result_items"]] == [1.0, 0.0]
    assert {i["method"] for i in evaluation["result_items"]} == {"KEY_MATCH"}


def test_cycle_records_a_heartbeat_and_is_idempotent(db, mcq_attempt) -> None:
    assessment_engine.run_cycle()
    assert worker_state.find_heartbeat() is not None
    again = assessment_engine.run_cycle()
    assert again.marked == 0
    assert db.evaluations.count_documents({"attempt_id": ObjectId(mcq_attempt)}) == 1


def test_mixed_attempt_is_partial_with_null_total(client, signed_in, db) -> None:
    make_rubric(db, 1)
    ids = [
        make_question(db, 1),
        make_question(db, 2, "SHORT"),
        make_question(db, 3, "DESCRIPTIVE", rubric_version_id=ObjectId(rubric_version_id(1))),
        make_question(db, 4, "ESSAY", word_limit=3000, rubric_version_id=None),
    ]
    attempt_id = start(client, signed_in, ids)
    answer(client, signed_in, attempt_id, ids[0], 0, selected_option_id="A")
    answer(client, signed_in, attempt_id, ids[1], 1, answer_text="Synthetic.")
    answer(client, signed_in, attempt_id, ids[2], 2, answer_text="A written answer.")
    answer(client, signed_in, attempt_id, ids[3], 3, answer_text="An essay body.")
    submit(client, signed_in, attempt_id)
    assessment_engine.run_cycle()
    attempt = stored(db, attempt_id)
    assert attempt["status"] == "COMPLETED_PARTIAL" and attempt["overall_mark"] is None
    items = db.evaluations.find_one({"attempt_id": attempt["_id"]})["result_items"]
    assert [(i["method"], i["mark"]) for i in items] == [
        ("KEY_MATCH", 1.0),
        ("RULE_CHECK", 5.0),
        ("SEMANTIC_FEEDBACK", None),
        ("HUMAN_REVIEW", None),
    ]
    # Subject "S1" is outside the M05 pilot (PA/CA): feedback unavailable, never a 0.
    assert items[2]["item_status"] == "FEEDBACK_UNAVAILABLE"
    assert items[2]["assessment"]["reasons"][0]["code"] == "subject_not_in_pilot"
    assert items[2]["writing_check"]["word_count"] == 3
    assert items[3]["item_status"] == "NOT_AUTO_GRADED"
    assert items[3]["writing_check"]["kind"] == "ESSAY"


def test_overdue_attempt_is_swept_and_marked_in_the_same_cycle(client, signed_in, db) -> None:
    attempt_id = start(client, signed_in, [make_question(db, 1)])
    past = utc_now() - timedelta(minutes=5)
    db.attempts.update_one({"_id": ObjectId(attempt_id)}, {"$set": {"deadline": past}})
    report = assessment_engine.run_cycle()
    assert report.swept == 1 and report.marked == 1
    attempt = stored(db, attempt_id)
    assert attempt["submission_reason"] == "DEADLINE"
    assert attempt["status"] == "COMPLETED" and attempt["overall_mark"] == 0.0


def test_a_lost_lease_discards_the_result(db, mcq_attempt) -> None:
    now = utc_now()
    claimed = attempts_repo.claim_next(now, now + timedelta(seconds=120), "token-a")
    assert claimed["status"] == "EVALUATING"
    evaluation = assessment_engine.build_evaluation(claimed, now)
    assert attempts_repo.commit_evaluation(claimed["_id"], "token-b", now, evaluation) is None
    later = now + timedelta(seconds=121)  # lease expired
    assert attempts_repo.commit_evaluation(claimed["_id"], "token-a", later, evaluation) is None
    assert stored(db, mcq_attempt)["overall_mark"] is None


def test_expired_lease_is_reclaimed_and_counted(db, mcq_attempt) -> None:
    now = utc_now()
    attempts_repo.claim_next(now, now - timedelta(seconds=1), "crashed")
    assessment_engine.run_cycle()
    attempt = stored(db, mcq_attempt)
    assert attempt["status"] == "COMPLETED" and attempt["retry_count"] == 1


def _boom(attempt, *_):
    raise assessment_rules.TransientEvaluationError("model down")


def test_failures_retry_three_times_then_fail_without_marks(db, mcq_attempt, monkeypatch) -> None:
    monkeypatch.setattr(assessment_rules, "grade_attempt", _boom)
    attempt_id = ObjectId(mcq_attempt)
    for expected in (1, 2, 3):
        assessment_engine.run_cycle()
        attempt = stored(db, mcq_attempt)
        assert attempt["status"] == "SUBMITTED" and attempt["retry_count"] == expected
        assert attempt["lease_until"] > utc_now()
        db.attempts.update_one({"_id": attempt_id}, {"$set": {"lease_until": utc_now()}})
    report = assessment_engine.run_cycle()
    assert report.failed == 1
    attempt = stored(db, mcq_attempt)
    assert attempt["status"] == "EVALUATION_FAILED" and attempt["overall_mark"] is None
    assert attempt["evaluation_error"] == "TransientEvaluationError"
    assert db.evaluations.count_documents({"attempt_id": attempt_id}) == 0


def test_crash_between_commit_and_mirror_is_recovered(db, mcq_attempt, monkeypatch) -> None:
    def crash(document):
        raise RuntimeError("process died")

    monkeypatch.setattr(assessment_engine.evaluations, "insert_once", crash)
    with pytest.raises(RuntimeError):
        assessment_engine.run_cycle()
    attempt = stored(db, mcq_attempt)
    assert attempt["status"] == "COMPLETED" and attempt["mirror_pending"] is True
    monkeypatch.undo()
    report = assessment_engine.run_cycle()
    assert report.mirrored == 1 and report.marked == 0
    assert stored(db, mcq_attempt)["mirror_pending"] is False
    assert db.evaluations.count_documents({"attempt_id": ObjectId(mcq_attempt)}) == 1
