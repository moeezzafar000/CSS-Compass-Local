"""M03 practice and quiz: start, resume, save one answer, submit, history, deadline sweep.

State machine (M03 writes only the first step; M09 owns the rest):

    IN_PROGRESS --submit / deadline--> SUBMITTED --M09--> EVALUATING
        --> COMPLETED | COMPLETED_PARTIAL | EVALUATION_FAILED

Every transition is one conditional update on one document (repositories/attempts.py).
"""

from datetime import datetime, timedelta
from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import attempts, subjects
from app.schemas.attempts import (
    AttemptDetail,
    AttemptHistoryQuery,
    AttemptMode,
    AttemptQuestion,
    AttemptStart,
    AttemptStarted,
    AttemptSubmitted,
    AttemptSummary,
    ResponseSave,
    ResponseSaved,
    SavedResponse,
)
from app.schemas.common import Page
from app.schemas.mock_papers import SectionClosed
from app.services import (
    assessment_rules,
    attempt_snapshots,
    attempt_timer,
    content_common,
    mock_papers,
    writing_rules,
)
from app.services.attempt_snapshots import invalid
from app.services.clock import utc_now

SWEEP_BATCH = 100


def _closed() -> AppError:
    return AppError(409, "ATTEMPT_CLOSED", "This attempt is already submitted.")


def _load(attempt_id: str, user_id: ObjectId) -> dict[str, Any]:
    attempt = attempts.find_owned(content_common.parse_id(attempt_id), user_id)
    if attempt is None:
        raise content_common.not_found()
    return attempt


def _close_if_overdue(attempt: dict[str, Any], now: datetime) -> dict[str, Any]:
    """Freeze an IN_PROGRESS attempt whose time has run out (no grace, issue 42)."""
    if attempt["status"] != attempts.IN_PROGRESS or not attempt_timer.is_past_deadline(
        attempt, now
    ):
        return attempt
    frozen = attempts.freeze(attempt["_id"], "DEADLINE", attempt["deadline"])
    return frozen or attempts.find_owned(attempt["_id"], attempt["user_id"]) or attempt


# --- API-14 -------------------------------------------------------------------------------


def _new_attempt(
    start: AttemptStart,
    user_id: ObjectId,
    snapshots: list[dict[str, Any]],
    now: datetime,
    paper: dict[str, Any] | None = None,
) -> dict[str, Any]:
    if paper is not None:  # T5 mock paper: the paper sets the time and the marks
        limit: int | None = paper["total_minutes"]
        paper = mock_papers.start_clock(paper, now)
    else:
        limit = attempt_timer.time_limit_minutes(snapshots) if start.timed else None
    deadline = now + timedelta(minutes=limit) if limit else None
    return {
        "user_id": user_id,
        "subject_id": ObjectId(start.subject_id),
        "topic_ids": [ObjectId(t) for t in start.topic_ids or []],
        "mode": start.mode.value,
        "status": attempts.IN_PROGRESS,
        "active": True,
        "timed": start.timed,
        "time_limit_minutes": limit,
        "deadline": deadline,
        "revision": 0,
        "snapshots": snapshots,
        "responses": [
            {
                "question_id": s["question_id"],
                "answer_text": None,
                "selected_option_id": None,
                "saved_at": None,
            }
            for s in snapshots
        ],
        # A mock paper counts only the questions to attempt, as the real paper does.
        "max_mark": paper["total_marks"] if paper else sum(s["max_mark"] for s in snapshots),
        "paper": paper,
        "started_at": now,
        "submitted_at": None,
        "submission_reason": None,
        # M09 fields, set to their "not marked yet" values. Never a stand-in 0.
        "evaluation_revision": 0,
        "overall_mark": None,
        "lease_token": None,
        "lease_until": None,
        "retry_count": 0,
        "next_retry_at": None,
        "pending_evaluation": None,
        "mirror_pending": False,
    }


def _active_conflict(attempt_id: ObjectId) -> AppError:
    return AppError(
        409,
        "ATTEMPT_ACTIVE",
        f"You already have an open attempt for this subject ({attempt_id}). "
        "Resume or submit it first.",
    )


def _clear_expired_active(user_id: ObjectId, subject_id: ObjectId, now: datetime) -> None:
    active = attempts.find_active(user_id, subject_id)
    if active is None:
        return
    if _close_if_overdue(active, now)["status"] == attempts.IN_PROGRESS:
        raise _active_conflict(active["_id"])


def start_attempt(start: AttemptStart, user_id: ObjectId) -> AttemptStarted:
    subject_id, owner, now = ObjectId(start.subject_id), user_id, utc_now()
    subject = subjects.find_by_id(subject_id)
    if subject is None:
        raise invalid("subject_id", "unknown_subject", "That subject does not exist.")
    paper = None
    if start.mode is AttemptMode.MOCK_PAPER:
        mock_papers.check_start(start)
    # An open attempt whose timer ran out is closed first, so it never blocks a new one.
    _clear_expired_active(owner, subject_id, now)
    if start.mode is AttemptMode.MOCK_PAPER:
        composed = mock_papers.compose_for_subject(subject)
        questions, paper = composed.questions, composed.layout
    else:
        questions = attempt_snapshots.choose_questions(start, subject_id)
    snapshots = attempt_snapshots.build_snapshots(questions)
    attempt_snapshots.check_size(snapshots)
    document = _new_attempt(start, owner, snapshots, now, paper)
    try:
        document["_id"] = attempts.insert(document)
    except attempts.ActiveAttemptError:
        active = attempts.find_active(owner, subject_id)
        raise _active_conflict(active["_id"] if active else subject_id) from None
    return AttemptStarted(**_started_fields(document))


# --- student views ------------------------------------------------------------------------


def _question(snapshot: dict[str, Any]) -> AttemptQuestion:
    return AttemptQuestion(
        question_id=str(snapshot["question_id"]),
        version=snapshot["version"],
        type=snapshot["type"],
        prompt=snapshot["prompt"],
        options=snapshot.get("options") if snapshot["type"] == "MCQ" else None,
        max_mark=snapshot["max_mark"],
        # The limit that is enforced on save, so the screen never promises more than the
        # server accepts. The snapshot itself keeps the question's own value.
        word_limit=writing_rules.effective_word_limit(snapshot["type"], snapshot.get("word_limit")),
        # Past-paper writing practice (D60) is saved but never assessed.
        marking_mode="UNMARKED"
        if snapshot.get("practice_only")
        else writing_rules.marking_mode_for(snapshot["type"]),
        numeric=snapshot["type"] == "SHORT" and assessment_rules.numeric_key(snapshot.get("key")),
    )


def _started_fields(attempt: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(attempt["_id"]),
        "mode": attempt["mode"],
        "subject_id": str(attempt["subject_id"]),
        "topic_ids": [str(t) for t in attempt.get("topic_ids", [])],
        "status": attempt["status"],
        "started_at": attempt["started_at"],
        "deadline": attempt.get("deadline"),
        "time_limit_minutes": attempt.get("time_limit_minutes"),
        "revision": attempt["revision"],
        "questions": [_question(s) for s in attempt["snapshots"]],
        "paper": mock_papers.layout_out(attempt.get("paper")),
    }


def _saved(response: dict[str, Any]) -> SavedResponse:
    return SavedResponse(
        question_id=str(response["question_id"]),
        answer_text=response.get("answer_text"),
        selected_option_id=response.get("selected_option_id"),
        saved_at=response["saved_at"],
    )


def read_attempt(attempt_id: str, user_id: ObjectId) -> AttemptDetail:
    now = utc_now()
    attempt = _close_if_overdue(_load(attempt_id, user_id), now)
    return AttemptDetail(
        **_started_fields(attempt),
        responses=[_saved(r) for r in attempt.get("responses", []) if r.get("saved_at")],
        server_time=now,
        submitted_at=attempt.get("submitted_at"),
        submission_reason=attempt.get("submission_reason"),
    )


# --- API-16 -------------------------------------------------------------------------------


def _position(attempt: dict[str, Any], question_id: str) -> int:
    for index, snapshot in enumerate(attempt["snapshots"]):
        if str(snapshot["question_id"]) == question_id.lower():
            return index
    raise content_common.not_found()


def _wrong_kind(path: str) -> AppError:
    return invalid(path, "wrong_answer_kind", "This answer type does not fit the question.")


def _mcq_answer(snapshot: dict[str, Any], body: ResponseSave) -> dict[str, Any]:
    if "answer_text" in body.model_fields_set:
        raise _wrong_kind("answer_text")
    option = body.selected_option_id
    if option is not None and option not in {o["id"] for o in snapshot.get("options") or []}:
        raise invalid("selected_option_id", "unknown_option", "That option is not offered.")
    return {"answer_text": None, "selected_option_id": option}


def _written_answer(snapshot: dict[str, Any], body: ResponseSave) -> dict[str, Any]:
    if "selected_option_id" in body.model_fields_set:
        raise _wrong_kind("selected_option_id")
    text = body.answer_text
    # Stored as typed (no trimming): M05 evidence offsets point into this exact text.
    if writing_rules.count_words(text) == 0:
        return {"answer_text": None, "selected_option_id": None}
    if (
        snapshot["type"] == "SHORT"
        and assessment_rules.numeric_key(snapshot.get("key"))
        and not assessment_rules.single_number(text)
    ):
        # Algorithm 5.7 step 03: a numeric answer's syntax is checked on save (D52).
        message = "This question needs one number, such as 3.14, with no units or words."
        raise invalid("answer_text", "not_a_number", message)
    limit = writing_rules.effective_word_limit(snapshot["type"], snapshot.get("word_limit"))
    if limit is not None and writing_rules.count_words(text) > limit:
        raise invalid(
            "answer_text",
            "word_limit_exceeded",
            f"The answer is over the {limit}-word limit.",
            "LIMIT_EXCEEDED",
        )
    return {"answer_text": text, "selected_option_id": None}


def save_response(
    attempt_id: str, question_id: str, body: ResponseSave, user_id: ObjectId
) -> ResponseSaved:
    now = utc_now()
    attempt = _close_if_overdue(_load(attempt_id, user_id), now)
    index = _position(attempt, question_id)
    if attempt["status"] != attempts.IN_PROGRESS:
        raise _closed()
    snapshot = attempt["snapshots"][index]
    answer = (_mcq_answer if snapshot["type"] == "MCQ" else _written_answer)(snapshot, body)
    mock_papers.check_save(attempt, snapshot["question_id"], answer, now)
    response = {"question_id": snapshot["question_id"], **answer, "saved_at": now}
    updated = attempts.save_response(
        attempt["_id"],
        attempt["user_id"],
        body.expected_revision,
        index,
        response,
        now,
    )
    if updated is None:
        current = _close_if_overdue(_load(attempt_id, user_id), utc_now())
        if current["status"] != attempts.IN_PROGRESS:
            raise _closed()
        raise AppError(409, "REVISION_CONFLICT", "This attempt changed in another tab. Reload it.")
    return ResponseSaved(
        attempt_id=attempt_id.lower(),
        question_id=str(snapshot["question_id"]),
        revision=updated["revision"],
        saved_at=now,
    )


# --- API-17 and the deadline sweep ---------------------------------------------------------


def submit_attempt(attempt_id: str, user_id: ObjectId) -> AttemptSubmitted:
    """Freeze once. A repeat call (or one after the deadline sweep) returns the current
    status and never queues a second evaluation."""
    attempt = _load(attempt_id, user_id)
    if attempt["status"] == attempts.IN_PROGRESS:
        now = utc_now()
        if attempt_timer.is_past_deadline(attempt, now):
            frozen = attempts.freeze(attempt["_id"], "DEADLINE", attempt["deadline"])
        else:
            # A practice attempt with nothing answered is refused (FR-023). The condition is
            # part of the freeze itself, so an answer cleared in another tab cannot slip by.
            # A mock paper may be handed in with every question skipped.
            practice = attempt["mode"] != AttemptMode.MOCK_PAPER
            frozen = attempts.freeze(attempt["_id"], "MANUAL", now, require_answer=practice)
        attempt = frozen or _load(attempt_id, user_id)
        if attempt["status"] == attempts.IN_PROGRESS:
            raise invalid(
                "answers",
                "blank_submission",
                "Answer at least one question before you submit.",
            )
    return AttemptSubmitted(
        attempt_id=str(attempt["_id"]),
        status=attempt["status"],
        submission_reason=attempt.get("submission_reason"),
    )


def close_section(attempt_id: str, section_key: str, user_id: ObjectId) -> SectionClosed:
    """T5 mock paper: hand in Part I early so Part II opens. A repeat call, or one after
    the part's time ended, returns the closing time already stored."""
    now = utc_now()
    attempt = _close_if_overdue(_load(attempt_id, user_id), now)
    index = mock_papers.timed_section_index(attempt, section_key)
    if attempt["status"] != attempts.IN_PROGRESS:
        raise _closed()
    if attempt["paper"]["sections"][index]["closes_at"] > now:
        updated = attempts.close_section(attempt["_id"], attempt["user_id"], index, now)
        attempt = updated or _load(attempt_id, user_id)
        if attempt["status"] != attempts.IN_PROGRESS:
            raise _closed()
    return SectionClosed(
        attempt_id=str(attempt["_id"]),
        section_key=section_key,
        closes_at=attempt["paper"]["sections"][index]["closes_at"],
        revision=attempt["revision"],
    )


def sweep_overdue(now: datetime | None = None, limit: int = SWEEP_BATCH) -> int:
    """Submit every attempt whose deadline has passed. For the M09 polling worker to call
    each cycle; safe to run anywhere, any number of times."""
    frozen = 0
    for attempt in attempts.find_overdue(now or utc_now(), limit):
        if attempts.freeze(attempt["_id"], "DEADLINE", attempt["deadline"]) is not None:
            frozen += 1
    return frozen


# --- API-40 -------------------------------------------------------------------------------


def _summary(attempt: dict[str, Any]) -> AttemptSummary:
    snapshots = attempt.get("snapshots", [])
    return AttemptSummary(
        id=str(attempt["_id"]),
        mode=attempt["mode"],
        subject_id=str(attempt["subject_id"]),
        status=attempt["status"],
        started_at=attempt.get("started_at"),
        submitted_at=attempt.get("submitted_at"),
        deadline=attempt.get("deadline"),
        question_count=len(snapshots),
        overall_mark=attempt.get("overall_mark"),
        max_mark=(attempt.get("paper") or {}).get("total_marks")
        or sum(s.get("max_mark", 0) for s in snapshots),
    )


def list_attempts(query: AttemptHistoryQuery, user_id: ObjectId) -> Page[AttemptSummary]:
    mode = query.mode.value if query.mode else None
    status = query.status.value if query.status else None
    skip = (query.page - 1) * query.page_size
    rows, total = attempts.find_page_for_user(user_id, mode, status, skip, query.page_size)
    return Page(
        items=[_summary(r) for r in rows], page=query.page, page_size=query.page_size, total=total
    )
