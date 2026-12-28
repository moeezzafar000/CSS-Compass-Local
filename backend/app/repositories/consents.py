"""The `consents` collection (M01)."""

from datetime import datetime
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING
from pymongo.collection import Collection

from app.db import get_db


def _consents() -> Collection:
    return get_db()["consents"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. A failure is not cached, so the next call retries."""
    _consents().create_index([("user_id", ASCENDING), ("purpose", ASCENDING)])


def insert(document: dict[str, Any]) -> None:
    ensure_indexes()
    _consents().insert_one(dict(document))


def find_by_user(user_id: ObjectId) -> list[dict[str, Any]]:
    return list(_consents().find({"user_id": user_id}))


def withdraw_all(user_id: ObjectId, now: datetime) -> None:
    """Stamp every consent still in force. Earlier withdrawal times are kept."""
    _consents().update_many(
        {"user_id": user_id, "withdrawn_at": None},
        {"$set": {"withdrawn_at": now}},
    )
