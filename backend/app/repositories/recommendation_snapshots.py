"""The `recommendation_snapshots` collection (M04 reasons, stored through M11; A1.19, FR-064).

One document is the stored explanation of one recommendation answer: who it was for, when, the
rule version, the filters, and for every suggestion the reason, the numbers, references to the
marked answers that counted and the resources with their revisions. It holds no answer text and
no marks, only ids and the rule's own numbers. Every read and write names the owner's id, so one
student can never reach another's record. Withdrawn resources are not filtered here; the service
suppresses them when a record is read.
"""

from contextlib import suppress
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.db import get_db
from app.repositories import _paging


def _snapshots() -> Collection:
    return get_db()["recommendation_snapshots"]


@lru_cache
def ensure_indexes() -> None:
    # Same definitions as app/db/indexes.py (tests/test_indexes.py checks they agree).
    _snapshots().create_index([("user_id", ASCENDING), ("fingerprint", ASCENDING)], unique=True)
    _snapshots().create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])


def store_once(user_id: ObjectId, fingerprint: str, document: dict[str, Any]) -> dict[str, Any]:
    """Store the record unless this student already has one with the same fingerprint, and
    return the stored one. The same recommendation twice is one record: the first, so its
    `created_at` stays the time it was first made. Safe when two requests race."""
    ensure_indexes()
    key = {"user_id": user_id, "fingerprint": fingerprint}
    with suppress(DuplicateKeyError):  # a parallel request inserted it first
        _snapshots().update_one(key, {"$setOnInsert": document}, upsert=True)
    stored = _snapshots().find_one(key)
    if stored is None:  # cannot happen unless it was deleted between the two calls
        raise RuntimeError("recommendation record vanished after it was stored")
    return stored


def find_owned(user_id: ObjectId, record_id: ObjectId) -> dict[str, Any] | None:
    return _snapshots().find_one({"_id": record_id, "user_id": user_id})


def find_page(user_id: ObjectId, skip: int, limit: int) -> tuple[list[dict[str, Any]], int]:
    """A student's records, newest first, without the stored items (only a count of them)."""
    projection = {"items": 0, "concept_reviews": 0}
    sort = [("created_at", DESCENDING), ("_id", DESCENDING)]
    rows, total = _paging.find_page(
        _snapshots(), {"user_id": user_id}, skip, limit, projection, sort
    )
    counts = {
        row["_id"]: row["suggestions"]
        for row in _snapshots().aggregate(
            [
                {"$match": {"_id": {"$in": [r["_id"] for r in rows]}, "user_id": user_id}},
                # Topic suggestions plus "Review this concept" ones (D40; absent before it).
                {
                    "$project": {
                        "suggestions": {
                            "$add": [
                                {"$size": "$items"},
                                {"$size": {"$ifNull": ["$concept_reviews", []]}},
                            ]
                        }
                    }
                },
            ]
        )
    }
    return [{**row, "suggestions": counts.get(row["_id"], 0)} for row in rows], total
