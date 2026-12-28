"""M03: API-16 save one answer, API-17 submit, the server timer and the deadline sweep."""

from datetime import timedelta

import pytest
from bson import ObjectId

from app.repositories import attempts as attempts_repo
from app.services import attempts as attempts_service
from app.services.clock import utc_now
from tests.factories.learning import OTHER_SUBJECT, SUBJECT, make_subject
from tests.factories.practice import make_question

ATTEMPTS = "/api/v1/attempts"


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)


@pytest.fixture
def attempt(client, signed_in, db) -> dict:
    """A QUESTION_BANK attempt with one MCQ, one SHORT (word limit 5) and one ESSAY."""
    ids = [
        make_question(db, 1),
        make_question(db, 2, "SHORT", word_limit=5),
        make_question(db, 3, "ESSAY", word_limit=None),
    ]
    body = {"mode": "QUESTION_BANK", "subject_id": SUBJECT, "question_ids": ids}
    response = client.post(ATTEMPTS, json=body, headers=signed_in)
    assert response.status_code == 201
    return {"id": response.json()["id"], "mcq": ids[0], "short": ids[1], "essay": ids[2]}


def put(client, csrf, attempt, qid, revision=0, **answer):
    url = f"{ATTEMPTS}/{attempt['id']}/responses/{qid}"
    return client.put(url, json={**answer, "expected_revision": revision}, headers=csrf)


def stored(db, attempt) -> dict:
    return db.attempts.find_one({"_id": ObjectId(attempt["id"])})


def set_deadline(db, attempt, delta: timedelta) -> None:
    deadline = utc_now() + delta
    db.attempts.update_one({"_id": ObjectId(attempt["id"])}, {"$set": {"deadline": deadline}})


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def test_save_mcq_bumps_the_revision(client, signed_in, db, attempt) -> None:
    response = put(client, signed_in, attempt, attempt["mcq"], selected_option_id="B")
    assert response.status_code == 200
    body = response.json()
    assert body["revision"] == 1 and body["saved"] is True
    assert body["attempt_id"] == attempt["id"] and body["question_id"] == attempt["mcq"]
    response = put(client, signed_in, attempt, attempt["mcq"], 1, selected_option_id=None)
    assert response.json()["revision"] == 2
    first = stored(db, attempt)["responses"][0]
    assert first["selected_option_id"] is None and first["saved_at"] is not None


def test_stale_revision_is_a_conflict(client, signed_in, attempt) -> None:
    assert put(client, signed_in, attempt, attempt["mcq"], 0, selected_option_id="A").is_success
    stale = put(client, signed_in, attempt, attempt["short"], 0, answer_text="late tab")
    assert error(stale) == (409, "REVISION_CONFLICT")


def test_a_repeat_after_a_lost_reply_is_refused_and_the_attempt_shows_what_was_stored(
    client, signed_in, attempt
) -> None:
    """What the quiz screen relies on to recover from a save whose reply never arrived.

    The first save is applied. The browser never hears back, so it repeats it with the same
    revision: that is a 409 (never a second write). Reading the attempt then tells it the new
    revision and the answer the server holds, so it can carry on without losing or doubling it.
    """
    first = put(client, signed_in, attempt, attempt["mcq"], 0, selected_option_id="B")
    assert first.status_code == 200  # ... imagine this reply was lost
    repeat = put(client, signed_in, attempt, attempt["mcq"], 0, selected_option_id="B")
    assert error(repeat) == (409, "REVISION_CONFLICT")

    detail = client.get(f"{ATTEMPTS}/{attempt['id']}", headers=signed_in).json()
    assert detail["revision"] == 1
    assert [(r["question_id"], r["selected_option_id"]) for r in detail["responses"]] == [
        (attempt["mcq"], "B")
    ]
    # Quoting the revision it read, the next save goes through.
    assert put(client, signed_in, attempt, attempt["short"], 1, answer_text="two words").is_success


def test_a_cleared_answer_reads_back_as_empty(client, signed_in, attempt) -> None:
    """The screen treats a response with no option and no text as "not answered"."""
    put(client, signed_in, attempt, attempt["mcq"], 0, selected_option_id="B")
    put(client, signed_in, attempt, attempt["mcq"], 1, selected_option_id=None)
    detail = client.get(f"{ATTEMPTS}/{attempt['id']}", headers=signed_in).json()
    assert detail["revision"] == 2
    assert [(r["selected_option_id"], r["answer_text"]) for r in detail["responses"]] == [
        (None, None)
    ]


def test_written_answers_are_stored_as_typed(client, signed_in, db, attempt) -> None:
    text = "  Two words\n"
    assert put(client, signed_in, attempt, attempt["short"], answer_text=text).is_success
    assert stored(db, attempt)["responses"][1]["answer_text"] == text
    assert put(client, signed_in, attempt, attempt["short"], 1, answer_text="   ").is_success
    assert stored(db, attempt)["responses"][1]["answer_text"] is None


def test_word_limits(client, signed_in, attempt) -> None:
    six = "one two three four five six"
    response = put(client, signed_in, attempt, attempt["short"], answer_text=six)
    assert error(response) == (422, "LIMIT_EXCEEDED")
    assert response.json()["error"]["fields"] == [
        {"path": "answer_text", "issue": "word_limit_exceeded"}
    ]
    # Essays without a stored word_limit still get the 3,000-word cap.
    essay = "word " * 3001
    assert error(put(client, signed_in, attempt, attempt["essay"], answer_text=essay)) == (
        422,
        "LIMIT_EXCEEDED",
    )
    assert put(client, signed_in, attempt, attempt["essay"], answer_text="word " * 3000).is_success


@pytest.mark.parametrize(
    ("which", "answer", "issue"),
    [
        ("mcq", {"selected_option_id": "Z"}, "unknown_option"),
        ("mcq", {"answer_text": "A"}, "wrong_answer_kind"),
        ("short", {"selected_option_id": "A"}, "wrong_answer_kind"),
    ],
)
def test_answer_must_fit_the_question(client, signed_in, attempt, which, answer, issue) -> None:
    response = put(client, signed_in, attempt, attempt[which], **answer)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["issue"] == issue


@pytest.mark.parametrize(
    "body",
    [
        {"expected_revision": 0},
        {"answer_text": "x", "selected_option_id": "A", "expected_revision": 0},
        {"answer_text": "x"},
        {"answer_text": "x", "expected_revision": 0, "saved_at": "2026-01-01T00:00:00Z"},
        {"answer_text": "x" * 30_001, "expected_revision": 0},
    ],
)
def test_malformed_saves(client, signed_in, attempt, body) -> None:
    url = f"{ATTEMPTS}/{attempt['id']}/responses/{attempt['short']}"
    assert client.put(url, json=body, headers=signed_in).status_code == 422


def test_unknown_question_or_attempt_is_not_found(client, signed_in, attempt) -> None:
    assert put(client, signed_in, attempt, "1" * 24, answer_text="x").status_code == 404
    missing = {"id": "0" * 24}
    assert put(client, signed_in, missing, attempt["mcq"], answer_text="x").status_code == 404


def test_save_needs_csrf(client, signed_in, attempt) -> None:
    url = f"{ATTEMPTS}/{attempt['id']}/responses/{attempt['mcq']}"
    body = {"selected_option_id": "A", "expected_revision": 0}
    assert client.put(url, json=body).status_code == 403


def test_submit_freezes_once(client, signed_in, db, attempt) -> None:
    put(client, signed_in, attempt, attempt["mcq"], selected_option_id="A")
    url = f"{ATTEMPTS}/{attempt['id']}/submit"
    first = client.post(url, headers=signed_in)
    assert first.status_code == 202
    assert first.json() == {
        "attempt_id": attempt["id"],
        "status": "SUBMITTED",
        "submission_reason": "MANUAL",
    }
    document = stored(db, attempt)
    assert document["active"] is False and document["revision"] == 2
    assert document["lease_until"] == document["submitted_at"]
    assert document["overall_mark"] is None and document["evaluation_revision"] == 0
    # Repeat: same answer, nothing changes. M09 moving it on shows the new status.
    assert client.post(url, headers=signed_in).json() == first.json()
    assert stored(db, attempt)["revision"] == 2
    db.attempts.update_one({"_id": document["_id"]}, {"$set": {"status": "EVALUATING"}})
    assert client.post(url, headers=signed_in).json()["status"] == "EVALUATING"
    late = put(client, signed_in, attempt, attempt["mcq"], 2, selected_option_id="B")
    assert error(late) == (409, "ATTEMPT_CLOSED")


def test_save_just_before_the_deadline_is_kept(client, signed_in, db, attempt) -> None:
    set_deadline(db, attempt, timedelta(seconds=2))
    assert put(client, signed_in, attempt, attempt["mcq"], selected_option_id="A").is_success
    assert stored(db, attempt)["responses"][0]["selected_option_id"] == "A"


def test_save_one_second_late_is_refused(client, signed_in, db, attempt) -> None:
    """Issue 42: no late-save grace. SRS FR-015: after expiry, late writes return 409."""
    set_deadline(db, attempt, -timedelta(seconds=1))
    late = put(client, signed_in, attempt, attempt["mcq"], selected_option_id="A")
    assert error(late) == (409, "ATTEMPT_CLOSED")
    document = stored(db, attempt)
    assert document["status"] == "SUBMITTED" and document["submission_reason"] == "DEADLINE"
    assert document["submitted_at"] == document["deadline"]
    assert document["responses"][0]["selected_option_id"] is None


def test_a_save_accepted_before_the_deadline_survives_a_refused_late_one(
    client, signed_in, db, attempt
) -> None:
    """The last acknowledged answer is the one frozen; a refused later save changes nothing."""
    assert put(client, signed_in, attempt, attempt["mcq"], selected_option_id="A").is_success
    set_deadline(db, attempt, -timedelta(seconds=1))
    late = put(client, signed_in, attempt, attempt["mcq"], 1, selected_option_id="B")
    assert error(late) == (409, "ATTEMPT_CLOSED")
    document = stored(db, attempt)
    assert document["status"] == "SUBMITTED"
    assert document["responses"][0]["selected_option_id"] == "A"
    detail = client.get(f"{ATTEMPTS}/{attempt['id']}").json()
    assert detail["status"] == "SUBMITTED"


def test_the_conditional_save_refuses_at_the_deadline_itself(
    client, signed_in, db, attempt
) -> None:
    """Algorithm 5.1 step 04 matches `deadline > now`, so the boundary instant is closed."""
    now = utc_now()
    document = stored(db, attempt)
    db.attempts.update_one({"_id": document["_id"]}, {"$set": {"deadline": now}})
    response = {"question_id": document["snapshots"][0]["question_id"], "saved_at": now}
    args = (document["_id"], document["user_id"], 0, 0, response)
    assert attempts_repo.save_response(*args, now) is None
    assert attempts_repo.save_response(*args, now - timedelta(milliseconds=1)) is not None


def test_save_after_the_deadline_closes_the_attempt(client, signed_in, db, attempt) -> None:
    set_deadline(db, attempt, -timedelta(minutes=1))
    late = put(client, signed_in, attempt, attempt["mcq"], selected_option_id="A")
    assert error(late) == (409, "ATTEMPT_CLOSED")
    document = stored(db, attempt)
    assert document["status"] == "SUBMITTED" and document["submission_reason"] == "DEADLINE"
    assert document["submitted_at"] == document["deadline"]
    assert document["responses"][0]["saved_at"] is None


def test_resume_after_deadline_shows_it_submitted(client, signed_in, db, attempt) -> None:
    set_deadline(db, attempt, -timedelta(minutes=5))
    detail = client.get(f"{ATTEMPTS}/{attempt['id']}").json()
    assert detail["status"] == "SUBMITTED" and detail["submission_reason"] == "DEADLINE"


def test_manual_submit_after_deadline_counts_as_deadline(client, signed_in, db, attempt) -> None:
    set_deadline(db, attempt, -timedelta(seconds=2))
    body = client.post(f"{ATTEMPTS}/{attempt['id']}/submit", headers=signed_in).json()
    assert body["submission_reason"] == "DEADLINE"


def test_sweep_submits_only_overdue_attempts(client, signed_in, db, attempt) -> None:
    make_question(db, 9, subject_id=OTHER_SUBJECT)
    body = {"mode": "QUESTION_BANK", "subject_id": OTHER_SUBJECT, "timed": True}
    running = client.post(ATTEMPTS, json=body, headers=signed_in).json()["id"]
    set_deadline(db, attempt, -timedelta(minutes=1))
    assert attempts_service.sweep_overdue() == 1
    assert attempts_service.sweep_overdue() == 0
    assert stored(db, attempt)["submission_reason"] == "DEADLINE"
    assert db.attempts.find_one({"_id": ObjectId(running)})["status"] == "IN_PROGRESS"


def test_sweep_closes_an_attempt_from_its_deadline_on(client, signed_in, db, attempt) -> None:
    """No grace in the sweep either: an attempt is overdue at its deadline."""
    deadline = utc_now() + timedelta(minutes=1)
    db.attempts.update_one({"_id": ObjectId(attempt["id"])}, {"$set": {"deadline": deadline}})
    assert attempts_service.sweep_overdue(deadline - timedelta(milliseconds=1)) == 0
    assert attempts_service.sweep_overdue(deadline) == 1
    document = stored(db, attempt)
    assert document["submission_reason"] == "DEADLINE" and document["submitted_at"] == deadline


def test_freeze_is_conditional(client, signed_in, db, attempt) -> None:
    attempt_id = ObjectId(attempt["id"])
    assert attempts_repo.freeze(attempt_id, "MANUAL", utc_now()) is not None
    assert attempts_repo.freeze(attempt_id, "DEADLINE", utc_now()) is None
