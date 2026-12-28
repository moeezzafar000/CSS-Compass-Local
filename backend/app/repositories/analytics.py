"""Read-only M12 queries (docs/modules/M12.md section 5). Nothing here writes a document.

The collections belong to other modules; M12 only reads them. `ensure_indexes` creates the
indexes M12 depends on (decision D7). Everything must run on MongoDB 6.0 and 8.0.
"""

from collections.abc import Iterable
from datetime import datetime
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING

from app.db import get_db

MARKED_STATUSES = ["COMPLETED", "COMPLETED_PARTIAL"]
OPEN_EVENTS = ["OPENED", "DOWNLOADED"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. A failure is not cached, so the next call retries."""
    db = get_db()
    db.evaluations.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])
    db.attempts.create_index([("started_at", ASCENDING)])
    db.attempts.create_index([("submitted_at", ASCENDING)])
    db.activity_events.create_index([("at", ASCENDING)])


def _window(from_: datetime | None, to: datetime | None) -> dict[str, datetime]:
    """`from_` inclusive, `to` exclusive."""
    return {k: v for k, v in (("$gte", from_), ("$lt", to)) if v is not None}


# ---- student (API-21) --------------------------------------------------------


def result_rows_pipeline(
    user_id: ObjectId,
    subject_id: ObjectId | None = None,
    question_type: str | None = None,
    from_: datetime | None = None,
    to: datetime | None = None,
) -> list[dict[str, Any]]:
    """One row per result item of the latest evaluation of each of the user's marked attempts.

    The date filter is on the attempt's `submitted_at`, so a re-evaluation never moves an old
    attempt into another week.
    """
    attempt_match: dict[str, Any] = {"user_id": user_id, "status": {"$in": MARKED_STATUSES}}
    if subject_id is not None:
        attempt_match["subject_id"] = subject_id
    if window := _window(from_, to):
        attempt_match["submitted_at"] = window
    pipeline: list[dict[str, Any]] = [
        {"$match": {"user_id": user_id}},
        {"$project": {"attempt_id": 1, "revision": 1, "result_items": 1}},
        {"$sort": {"attempt_id": 1, "revision": -1}},
        {"$group": {"_id": "$attempt_id", "result_items": {"$first": "$result_items"}}},
        {
            "$lookup": {
                "from": "attempts",
                "localField": "_id",
                "foreignField": "_id",
                "pipeline": [
                    {"$match": attempt_match},
                    {
                        "$project": {
                            "_id": 0,
                            "submitted_at": 1,
                            "subject_id": 1,
                            "snapshots.question_id": 1,
                            "snapshots.type": 1,
                            "snapshots.max_mark": 1,
                        }
                    },
                ],
                "as": "attempt",
            }
        },
        {"$unwind": "$attempt"},
        {"$unwind": "$result_items"},
        {
            "$project": {
                "_id": 0,
                "item": "$result_items",
                "attempt_id": "$_id",
                "subject_id": "$attempt.subject_id",
                "submitted_at": "$attempt.submitted_at",
                "snapshot": {
                    "$arrayElemAt": [
                        {
                            "$filter": {
                                "input": "$attempt.snapshots",
                                "as": "s",
                                "cond": {"$eq": ["$$s.question_id", "$result_items.question_id"]},
                            }
                        },
                        0,
                    ]
                },
            }
        },
        # An item with no frozen snapshot cannot be placed, so it is not counted.
        {"$match": {"snapshot": {"$type": "object"}}},
    ]
    if question_type is not None:
        pipeline.append({"$match": {"snapshot.type": question_type}})
    pipeline.append(
        {
            "$project": {
                "submitted_at": 1,
                "question_type": "$snapshot.type",
                "attempt_id": 1,
                "subject_id": 1,
                "method": "$item.method",
                "mark": "$item.mark",
                "max_mark": {"$ifNull": ["$item.max_mark", "$snapshot.max_mark"]},
                "coverage_index": "$item.coverage_index",
                "rubric_version": "$item.rubric_version",
            }
        }
    )
    return pipeline


def find_result_rows(
    user_id: ObjectId,
    subject_id: ObjectId | None = None,
    question_type: str | None = None,
    from_: datetime | None = None,
    to: datetime | None = None,
) -> list[dict[str, Any]]:
    pipeline = result_rows_pipeline(user_id, subject_id, question_type, from_, to)
    return list(get_db().evaluations.aggregate(pipeline, allowDiskUse=True))


def has_results(user_id: ObjectId) -> bool:
    """Whether the user has any result item at all, whatever the filters."""
    pipeline = [*result_rows_pipeline(user_id), {"$limit": 1}]
    return any(get_db().evaluations.aggregate(pipeline, allowDiskUse=True))


def topic_names(topic_ids: Iterable[ObjectId]) -> dict[ObjectId, str]:
    documents = get_db().topics.find({"_id": {"$in": list(topic_ids)}}, {"name": 1})
    return {d["_id"]: d["name"] for d in documents if "name" in d}


# ---- admin (API-38): counts and ids only, never answers or marks -------------


def count_attempts(
    date_field: str, from_: datetime | None, to: datetime | None, status: str | None = None
) -> int:
    """Attempts whose `date_field` is set and inside the window."""
    query: dict[str, Any] = {date_field: _window(from_, to) or {"$type": "date"}}
    if status is not None:
        query["status"] = status
    return get_db().attempts.count_documents(query)


def _distinct_users(collection: str, date_field: str, window: dict[str, datetime]) -> set[Any]:
    pipeline = [
        {"$match": {date_field: window or {"$type": "date"}}},
        {"$group": {"_id": "$user_id"}},
    ]
    documents = get_db()[collection].aggregate(pipeline, allowDiskUse=True)
    return {d["_id"] for d in documents if d["_id"] is not None}


def active_user_ids(from_: datetime | None, to: datetime | None) -> set[Any]:
    """Users with an attempt started or an activity event in the window. Ids stay server side."""
    window = _window(from_, to)
    return _distinct_users("attempts", "started_at", window) | _distinct_users(
        "activity_events", "at", window
    )


def resource_status_counts() -> dict[str, int]:
    documents = get_db().resources.aggregate([{"$group": {"_id": "$status", "n": {"$sum": 1}}}])
    return {d["_id"]: d["n"] for d in documents}


def _open_match(from_: datetime | None, to: datetime | None) -> dict[str, Any]:
    match: dict[str, Any] = {"event": {"$in": OPEN_EVENTS}}
    if window := _window(from_, to):
        match["at"] = window
    return {"$match": match}


def resource_open_counts(from_: datetime | None, to: datetime | None) -> dict[str, int]:
    pipeline = [_open_match(from_, to), {"$group": {"_id": "$event", "n": {"$sum": 1}}}]
    return {d["_id"]: d["n"] for d in get_db().activity_events.aggregate(pipeline)}


def top_published_resources(
    from_: datetime | None, to: datetime | None, limit: int
) -> list[dict[str, Any]]:
    pipeline = [
        _open_match(from_, to),
        {"$group": {"_id": "$resource_id", "opens": {"$sum": 1}}},
        {
            "$lookup": {
                "from": "resources",
                "localField": "_id",
                "foreignField": "_id",
                "pipeline": [
                    {"$match": {"status": "PUBLISHED"}},
                    {"$project": {"_id": 0, "title": 1}},
                ],
                "as": "resource",
            }
        },
        # Drops withdrawn and unpublished resources before the limit.
        {"$unwind": "$resource"},
        {"$sort": {"opens": -1, "_id": 1}},
        {"$limit": limit},
        {"$project": {"opens": 1, "title": "$resource.title"}},
    ]
    return list(get_db().activity_events.aggregate(pipeline, allowDiskUse=True))
