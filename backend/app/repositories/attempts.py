"""The `attempts` collection (M03 Abdul Moiz). Shape: docs/modules/M03.md.

We assume a standalone MongoDB (no transactions), so every state change here is ONE
`find_one_and_update` on one document, with the expected status (and revision) in the
filter. Answers and snapshots are embedded for that reason.

`find_marked_for_user` was added by M04 (docs/modules/M04.md, decision D8) and is read by
M04/M12; keep its behaviour. The "M09 worker" section at the end is M09's (docs/modules/M09.md):
every later status change after SUBMITTED, each one fenced by the lease token.
"""

from collections.abc import Iterable
from datetime import datetime
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.db import get_db

IN_PROGRESS = "IN_PROGRESS"
SUBMITTED = "SUBMITTED"
EVALUATING = "EVALUATING"
EVALUATION_FAILED = "EVALUATION_FAILED"
MARKED_STATUSES = ("COMPLETED", "COMPLETED_PARTIAL")

# Only what M04/M12 need from the frozen snapshots: never the key or the rubric.
_SNAPSHOT_FIELDS = ("question_id", "type", "topic_ids", "max_mark")


class ActiveAttemptError(Exception):
    """The user already has an IN_PROGRESS attempt for this subject (unique partial index)."""


def _attempts() -> Collection:
    return get_db()["attempts"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. The same definitions as app/db/indexes.py (M11)."""
    attempts = _attempts()
    attempts.create_index([("user_id", ASCENDING), ("started_at", DESCENDING)])
    attempts.create_index([("status", ASCENDING), ("lease_until", ASCENDING)])
    # One open attempt per user and subject. `active` is true only while IN_PROGRESS;
    # MongoDB 6.0 partial filters cannot use $in/$ne, hence the separate flag.
    attempts.create_index(
        [("user_id", ASCENDING), ("subject_id", ASCENDING)],
        unique=True,
        partialFilterExpression={"active": True},
    )
    attempts.create_index([("started_at", ASCENDING)])
    attempts.create_index([("submitted_at", ASCENDING)])
    attempts.create_index([("mirror_pending", ASCENDING)])  # M09 mirror recovery


def insert(document: dict[str, Any]) -> ObjectId:
    ensure_indexes()
    try:
        return _attempts().insert_one(dict(document)).inserted_id
    except DuplicateKeyError as exc:
        raise ActiveAttemptError from exc


def find_owned(attempt_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
    return _attempts().find_one({"_id": attempt_id, "user_id": user_id})


def find_active(user_id: ObjectId, subject_id: ObjectId) -> dict[str, Any] | None:
    return _attempts().find_one({"user_id": user_id, "subject_id": subject_id, "active": True})


def save_response(
    attempt_id: ObjectId,
    user_id: ObjectId,
    expected_revision: int,
    index: int,
    response: dict[str, Any],
    now: datetime,
) -> dict[str, Any] | None:
    """Write one answer into `responses[index]` and bump the revision, atomically.

    Matches only an IN_PROGRESS attempt at `expected_revision` whose deadline (if any) is
    still ahead of `now` (SRS Algorithm 5.1 step 04: deadline > now). None means one of
    those did not hold.
    """
    return _attempts().find_one_and_update(
        {
            "_id": attempt_id,
            "user_id": user_id,
            "status": IN_PROGRESS,
            "revision": expected_revision,
            "$or": [{"deadline": None}, {"deadline": {"$gt": now}}],
        },
        {"$set": {f"responses.{index}": response}, "$inc": {"revision": 1}},
        return_document=ReturnDocument.AFTER,
    )


def freeze(
    attempt_id: ObjectId, reason: str, submitted_at: datetime, require_answer: bool = False
) -> dict[str, Any] | None:
    """IN_PROGRESS -> SUBMITTED, once. API-17 and the deadline sweep both use this.

    A second call finds nothing (None). The lease fields start so the M09 worker can claim
    the attempt at once with {status: SUBMITTED, lease_until <= now}. With `require_answer`
    it also finds nothing while every response is blank (a practice submit, FR-023).
    """
    match: dict[str, Any] = {"_id": attempt_id, "status": IN_PROGRESS}
    if require_answer:
        # Blank answers are stored as null (services/attempts.py), so "not null" is "answered".
        match["responses"] = {
            "$elemMatch": {
                "$or": [{"answer_text": {"$ne": None}}, {"selected_option_id": {"$ne": None}}]
            }
        }
    return _attempts().find_one_and_update(
        match,
        {
            "$set": {
                "status": SUBMITTED,
                "active": False,
                "submitted_at": submitted_at,
                "submission_reason": reason,
                "lease_token": None,
                "lease_until": submitted_at,
                "next_retry_at": None,
            },
            "$inc": {"revision": 1},
        },
        return_document=ReturnDocument.AFTER,
    )


def close_section(
    attempt_id: ObjectId, user_id: ObjectId, index: int, now: datetime
) -> dict[str, Any] | None:
    """T5 mock paper: hand in a timed part (Part I) early by moving its closing time to now.

    Matches only while the attempt is open and the part has not closed yet. The revision is
    bumped so a save that read the old closing time cannot land after this.
    """
    closes_at = f"paper.sections.{index}.closes_at"
    return _attempts().find_one_and_update(
        {"_id": attempt_id, "user_id": user_id, "status": IN_PROGRESS, closes_at: {"$gt": now}},
        {
            "$set": {closes_at: now, f"paper.sections.{index}.handed_in": True},
            "$inc": {"revision": 1},
        },
        return_document=ReturnDocument.AFTER,
    )


def find_overdue(now: datetime, limit: int) -> list[dict[str, Any]]:
    """IN_PROGRESS attempts whose deadline is not after `now`, oldest first."""
    query = {"status": IN_PROGRESS, "deadline": {"$lte": now}}
    cursor = _attempts().find(query, {"deadline": 1}).sort("deadline", ASCENDING)
    return list(cursor.limit(limit))


_SUMMARY_FIELDS = {
    name: 1
    for name in (
        "mode",
        "subject_id",
        "status",
        "started_at",
        "submitted_at",
        "deadline",
        "overall_mark",
        "snapshots.max_mark",
        "paper.total_marks",
    )
}


def find_page_for_user(
    user_id: ObjectId, mode: str | None, status: str | None, skip: int, limit: int
) -> tuple[list[dict[str, Any]], int]:
    """The user's attempts, newest start first (index {user_id: 1, started_at: -1})."""
    query: dict[str, Any] = {"user_id": user_id}
    query.update({k: v for k, v in (("mode", mode), ("status", status)) if v is not None})
    cursor = _attempts().find(query, _SUMMARY_FIELDS)
    cursor = cursor.sort([("started_at", DESCENDING), ("_id", DESCENDING)])
    return list(cursor.skip(skip).limit(limit)), _attempts().count_documents(query)


def find_marked_for_user(
    user_id: ObjectId,
    attempt_ids: Iterable[ObjectId],
    subject_id: ObjectId | None = None,
    from_: datetime | None = None,
    to: datetime | None = None,
    extra_fields: tuple[str, ...] = (),
) -> list[dict[str, Any]]:
    """The user's COMPLETED / COMPLETED_PARTIAL attempts among `attempt_ids`.

    `from_` is inclusive and `to` exclusive, both on `submitted_at`. `extra_fields` are more
    snapshot fields to return (M04 concept reviews read `prompt` and the frozen rubric's
    concepts).
    """
    query: dict[str, Any] = {
        "user_id": user_id,
        "_id": {"$in": list(attempt_ids)},
        "status": {"$in": list(MARKED_STATUSES)},
    }
    if subject_id is not None:
        query["subject_id"] = subject_id
    window = {k: v for k, v in (("$gte", from_), ("$lt", to)) if v is not None}
    if window:
        query["submitted_at"] = window
    projection = {"subject_id": 1, "submitted_at": 1}
    projection.update({f"snapshots.{field}": 1 for field in (*_SNAPSHOT_FIELDS, *extra_fields)})
    return list(_attempts().find(query, projection))


def answered_question_ids_by_subject(
    user_id: ObjectId, subject_ids: Iterable[ObjectId]
) -> dict[ObjectId, set[ObjectId]]:
    """M01 FR-004: distinct questions the user answered, per subject, in handed-in attempts.

    An answer counts once handed in (any status but IN_PROGRESS); a blank answer is stored as
    null and never counts. Uses the {user_id, started_at} index.
    """
    pipeline: list[dict[str, Any]] = [
        {
            "$match": {
                "user_id": user_id,
                "subject_id": {"$in": list(subject_ids)},
                "status": {"$ne": IN_PROGRESS},
            }
        },
        {"$project": {"subject_id": 1, "responses": 1}},
        {"$unwind": "$responses"},
        {
            "$match": {
                "$or": [
                    {"responses.answer_text": {"$ne": None}},
                    {"responses.selected_option_id": {"$ne": None}},
                ]
            }
        },
        {"$group": {"_id": "$subject_id", "question_ids": {"$addToSet": "$responses.question_id"}}},
    ]
    return {row["_id"]: set(row["question_ids"]) for row in _attempts().aggregate(pipeline)}


# --- M09 worker ---------------------------------------------------------------------------
# Claim -> commit -> mirror (SRS Algorithm 5.2). Each step is one conditional update; a
# commit or retry only lands while the caller still holds `lease_token`.


def claim_next(now: datetime, lease_until: datetime, token: str) -> dict[str, Any] | None:
    """Take the oldest SUBMITTED attempt that is due, or an EVALUATING one whose lease ran
    out (a crashed worker). Index {status: 1, lease_until: 1}.

    Reclaiming an EVALUATING attempt counts as a retry, so a crash loop ends in
    EVALUATION_FAILED instead of running forever. The update is a pipeline (MongoDB 4.2+)
    so `$status` there is the value before the update.
    """
    reclaimed = {"$eq": ["$status", EVALUATING]}
    retries = {"$ifNull": ["$retry_count", 0]}
    return _attempts().find_one_and_update(
        {"status": {"$in": [SUBMITTED, EVALUATING]}, "lease_until": {"$lte": now}},
        [
            {
                "$set": {
                    "retry_count": {"$cond": [reclaimed, {"$add": [retries, 1]}, retries]},
                    "status": EVALUATING,
                    "lease_token": token,
                    "lease_until": lease_until,
                }
            }
        ],
        sort=[("lease_until", ASCENDING)],
        return_document=ReturnDocument.AFTER,
    )


def _leased(attempt_id: ObjectId, token: str) -> dict[str, Any]:
    return {"_id": attempt_id, "status": EVALUATING, "lease_token": token}


def renew_lease(attempt_id: ObjectId, token: str, now: datetime, lease_until: datetime) -> bool:
    """Extend a live lease (slow semantic marking). False: the lease was already lost."""
    result = _attempts().update_one(
        {**_leased(attempt_id, token), "lease_until": {"$gt": now}},
        {"$set": {"lease_until": lease_until}},
    )
    return result.matched_count == 1


def commit_evaluation(
    attempt_id: ObjectId, token: str, now: datetime, evaluation: dict[str, Any]
) -> dict[str, Any] | None:
    """Store the result on the attempt in one update, only under a live lease. The result
    also goes into `pending_evaluation` until the evaluations mirror has it. None: the lease
    was lost, so the caller discards its result."""
    return _attempts().find_one_and_update(
        {**_leased(attempt_id, token), "lease_until": {"$gt": now}},
        {
            "$set": {
                "status": evaluation["status"],
                "overall_mark": evaluation["overall_mark"],
                "evaluation_revision": evaluation["revision"],
                "evaluated_at": now,
                "pending_evaluation": evaluation,
                "mirror_pending": True,
                "lease_token": None,
                "lease_until": None,
                "next_retry_at": None,
                "evaluation_error": None,
            }
        },
        return_document=ReturnDocument.AFTER,
    )


def schedule_retry(
    attempt_id: ObjectId, token: str, retry_count: int, retry_at: datetime, error: str
) -> bool:
    """Back to SUBMITTED, claimable again at `retry_at`."""
    result = _attempts().update_one(
        _leased(attempt_id, token),
        {
            "$set": {
                "status": SUBMITTED,
                "lease_token": None,
                "lease_until": retry_at,
                "next_retry_at": retry_at,
                "retry_count": retry_count,
                "evaluation_error": error,
            }
        },
    )
    return result.modified_count == 1


def mark_failed(attempt_id: ObjectId, token: str, error: str) -> bool:
    """EVALUATION_FAILED after the last retry. Marks stay null."""
    result = _attempts().update_one(
        _leased(attempt_id, token),
        {
            "$set": {
                "status": EVALUATION_FAILED,
                "lease_token": None,
                "lease_until": None,
                "next_retry_at": None,
                "evaluation_error": error,
            }
        },
    )
    return result.modified_count == 1


def find_mirror_pending(limit: int) -> list[dict[str, Any]]:
    """Committed results the evaluations collection may not have yet (index {mirror_pending})."""
    projection = {"pending_evaluation": 1, "evaluation_revision": 1}
    return list(_attempts().find({"mirror_pending": True}, projection).limit(limit))


def clear_mirror(attempt_id: ObjectId, revision: int) -> None:
    """Only once the evaluations copy is durable. Matches the revision, so a newer
    commit's pending result is never cleared by an older mirror."""
    _attempts().update_one(
        {"_id": attempt_id, "mirror_pending": True, "evaluation_revision": revision},
        {"$set": {"mirror_pending": False, "pending_evaluation": None}},
    )
