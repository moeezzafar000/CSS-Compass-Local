"""Review requests use the existing active attempt/question unique index and purge path."""

from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.errors import DuplicateKeyError

from app.db import get_db

Row = dict[str, Any]


def create(row: Row) -> bool:
    try:
        get_db().review_requests.insert_one(row)
        return True
    except DuplicateKeyError:
        return False


def owned(user: ObjectId, attempt: ObjectId) -> list[Row]:
    return list(
        get_db().review_requests.find({"user_id": user, "attempt_id": attempt, "active": True})
    )


def queue(reviewer: ObjectId) -> list[Row]:
    return list(
        get_db()
        .review_requests.find(
            {
                "active": True,
                "$or": [
                    {"state": "WAITING", "reviewer_id": None},
                    {"state": "ASSIGNED", "reviewer_id": reviewer},
                ],
            }
        )
        .sort("created_at", 1)
    )


def assigned(rid: ObjectId, reviewer: ObjectId) -> Row | None:
    return get_db().review_requests.find_one(
        {"_id": rid, "reviewer_id": reviewer, "state": "ASSIGNED", "active": True}
    )


def change(rid: ObjectId, expected: Row, changes: Row, event: Row) -> Row | None:
    return get_db().review_requests.find_one_and_update(
        {"_id": rid, "active": True, **expected},
        {"$set": changes, "$push": {"history": event}, "$inc": {"revision": 1}},
        return_document=ReturnDocument.AFTER,
    )
