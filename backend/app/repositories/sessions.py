"""The `sessions` collection (M01). Only token digests are ever stored."""

from datetime import datetime
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING
from pymongo.collection import Collection

from app.db import get_db


def _sessions() -> Collection:
    return get_db()["sessions"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. A failure is not cached, so the next call retries."""
    _sessions().create_index([("token_hash", ASCENDING)], unique=True)
    # Housekeeping only: expiry is enforced by the service on every request.
    _sessions().create_index([("expires_at", ASCENDING)], expireAfterSeconds=0)
    _sessions().create_index([("user_id", ASCENDING)])


def insert(document: dict[str, Any]) -> None:
    ensure_indexes()
    _sessions().insert_one(dict(document))


def find_by_token_hash(token_hash: str) -> dict[str, Any] | None:
    return _sessions().find_one({"token_hash": token_hash})


def touch(session_id: ObjectId, user_id: ObjectId, now: datetime) -> None:
    _sessions().update_one({"_id": session_id, "user_id": user_id}, {"$set": {"last_seen": now}})


def set_csrf_hash(session_id: ObjectId, user_id: ObjectId, csrf_token_hash: str) -> bool:
    """Replace the session's CSRF digest. False if the session was revoked meanwhile."""
    result = _sessions().update_one(
        {"_id": session_id, "user_id": user_id, "revoked_at": None},
        {"$set": {"csrf_token_hash": csrf_token_hash}},
    )
    return result.matched_count == 1


def revoke(session_id: ObjectId, user_id: ObjectId, now: datetime) -> None:
    _sessions().update_one(
        {"_id": session_id, "user_id": user_id, "revoked_at": None},
        {"$set": {"revoked_at": now}},
    )


def revoke_all(user_id: ObjectId, now: datetime) -> None:
    _sessions().update_many(
        {"user_id": user_id, "revoked_at": None},
        {"$set": {"revoked_at": now}},
    )
