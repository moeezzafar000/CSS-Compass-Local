"""The `users` collection (M01)."""

from datetime import datetime
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.db import get_db


class DuplicateEmailError(Exception):
    pass


def _users() -> Collection:
    return get_db()["users"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. A failure is not cached, so the next call retries."""
    _users().create_index([("email_normalized", ASCENDING)], unique=True)
    _users().create_index([("status", ASCENDING), ("role", ASCENDING)])


def insert(document: dict[str, Any]) -> dict[str, Any]:
    # Uniqueness depends on the index, so never insert without it.
    ensure_indexes()
    stored = dict(document)
    try:
        stored["_id"] = _users().insert_one(stored).inserted_id
    except DuplicateKeyError as exc:
        raise DuplicateEmailError from exc
    return stored


def find_by_email(email_normalized: str) -> dict[str, Any] | None:
    return _users().find_one({"email_normalized": email_normalized})


def find_by_id(user_id: ObjectId) -> dict[str, Any] | None:
    return _users().find_one({"_id": user_id})


def update(user_id: ObjectId, changes: dict[str, Any], now: datetime) -> dict[str, Any] | None:
    return _users().find_one_and_update(
        {"_id": user_id},
        {"$set": {**changes, "updated_at": now}},
        return_document=ReturnDocument.AFTER,
    )


def set_status_if(
    user_id: ObjectId, expected: str, status: str, now: datetime
) -> dict[str, Any] | None:
    """Move the status only if it is still `expected`. None means someone else moved it first."""
    return _users().find_one_and_update(
        {"_id": user_id, "status": expected},
        {"$set": {"status": status, "updated_at": now}},
        return_document=ReturnDocument.AFTER,
    )


def set_password_hash_if(
    user_id: ObjectId, expected_hash: str, password_hash: str, now: datetime
) -> dict[str, Any] | None:
    """Replace the hash only if it is still `expected_hash`. None means it changed meanwhile."""
    return _users().find_one_and_update(
        {"_id": user_id, "password_hash": expected_hash},
        {"$set": {"password_hash": password_hash, "updated_at": now}},
        return_document=ReturnDocument.AFTER,
    )


def find_page(status: str | None, skip: int, limit: int,role: str | None=None,q: str="") -> tuple[list[dict[str, Any]], int]:
    """M10 admin list (API-51): newest accounts first, optionally of one status."""
    query = {"status": status} if status is not None else {}
    if role:
        query["role"]=role
    if q.strip():
        import re
        term=re.compile(re.escape(q.strip()),re.I)
        query["$or"]=[{"name":term},{"email_normalized":term}]
    cursor = _users().find(query, {"password_hash": 0})
    cursor = cursor.sort([("created_at", DESCENDING), ("_id", DESCENDING)])
    return list(cursor.skip(skip).limit(limit)), _users().count_documents(query)
