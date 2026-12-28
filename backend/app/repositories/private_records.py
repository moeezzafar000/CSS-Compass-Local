"""Every collection that holds one student's private records, for the account purge (FR-077).

This is the one list to update when a new collection stores data about a user. Shared content
(subjects, resources, questions, rubrics, articles) is never touched. `audit_events` is not
private content: it holds ids and action names only and expires after 180 days (SRS retention).

The purge deletes in a fixed order with the account row last, so a failure part way leaves a
PENDING_DELETION account that the retry finishes. Each step is one `delete_many`, which is
safe to repeat. Works on MongoDB 6.0 and 8.0 (no transactions needed).
"""

from typing import Any

from bson import ObjectId

from app.db import get_db

# (collection, field holding the user's id). Evaluations also go by attempt id, below.
BY_USER: tuple[tuple[str, str], ...] = (
    ("sessions", "user_id"),
    ("bookmarks", "user_id"),
    ("activity_events", "user_id"),
    ("consents", "user_id"),
    ("review_requests", "user_id"),
    ("evaluations", "user_id"),
    ("recommendation_snapshots", "user_id"),  # A1.19: why a recommendation was made
    ("attempts", "user_id"),
    ("users", "_id"),
)
COLLECTIONS = tuple(name for name, _ in BY_USER)


def _require_id(user_id: Any) -> ObjectId:
    """`{"user_id": None}` would match every document without the field, so refuse it."""
    if not isinstance(user_id, ObjectId):
        raise TypeError("the purge needs the user's ObjectId")
    return user_id


def _attempt_ids(user_id: ObjectId) -> list[ObjectId]:
    return [a["_id"] for a in get_db()["attempts"].find({"user_id": user_id}, {"_id": 1})]


def _query(collection: str, field: str, user_id: ObjectId) -> dict[str, Any]:
    if collection == "evaluations":
        # An evaluation belongs to the student through its attempt even if user_id is missing.
        return {"$or": [{"user_id": user_id}, {"attempt_id": {"$in": _attempt_ids(user_id)}}]}
    return {field: user_id}


def _delete_many(collection: str, query: dict[str, Any]) -> int:
    return get_db()[collection].delete_many(query).deleted_count


def delete_for_user(user_id: ObjectId) -> dict[str, int]:
    """Delete everything in BY_USER for this user. Returns how many were removed per collection."""
    user_id = _require_id(user_id)
    return {
        collection: _delete_many(collection, _query(collection, field, user_id))
        for collection, field in BY_USER
    }


def remaining_for_user(user_id: ObjectId) -> dict[str, int]:
    """What is still there, per collection, after a purge (to catch a late write)."""
    user_id = _require_id(user_id)
    left = {}
    for collection, field in BY_USER:
        count = get_db()[collection].count_documents(_query(collection, field, user_id))
        if count:
            left[collection] = count
    return left
