"""The `bookmarks` collection (M02). Always filtered by the signed-in user's id."""

from collections.abc import Iterable
from contextlib import suppress
from datetime import datetime
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.db import get_db


def _bookmarks() -> Collection:
    return get_db()["bookmarks"]


@lru_cache
def ensure_indexes() -> None:
    _bookmarks().create_index([("user_id", ASCENDING), ("resource_id", ASCENDING)], unique=True)
    _bookmarks().create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])


def add(user_id: ObjectId, resource_id: ObjectId, now: datetime) -> dict[str, Any]:
    """Idempotent: a repeat keeps the first `created_at`."""
    ensure_indexes()
    key = {"user_id": user_id, "resource_id": resource_id}
    with suppress(DuplicateKeyError):  # a parallel request inserted it first
        _bookmarks().update_one(key, {"$setOnInsert": {"created_at": now}}, upsert=True)
    return _bookmarks().find_one(key) or {**key, "created_at": now}


def remove(user_id: ObjectId, resource_id: ObjectId) -> None:
    _bookmarks().delete_one({"user_id": user_id, "resource_id": resource_id})


def find_for_user_newest_first(user_id: ObjectId) -> list[dict[str, Any]]:
    """Id and date of every bookmark of one user. A student has a handful, not thousands."""
    cursor = _bookmarks().find({"user_id": user_id}, {"resource_id": 1, "created_at": 1})
    return list(cursor.sort([("created_at", DESCENDING), ("_id", DESCENDING)]))


def bookmarked_among(user_id: ObjectId, resource_ids: Iterable[ObjectId]) -> set[ObjectId]:
    query = {"user_id": user_id, "resource_id": {"$in": list(resource_ids)}}
    return set(_bookmarks().distinct("resource_id", query))
