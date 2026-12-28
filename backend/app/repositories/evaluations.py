"""The `evaluations` collection: the immutable, idempotent history mirror (M09).

Owner: M09 Malik. `find_for_user` was added by M04 (docs/modules/M04.md, decision D8) and is
read by M04/M12; keep its behaviour. One document per (attempt_id, revision), never updated.
"""

from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.db import get_db


def _evaluations() -> Collection:
    return get_db()["evaluations"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. The same definitions as app/db/indexes.py (M11)."""
    evaluations = _evaluations()
    evaluations.create_index([("attempt_id", ASCENDING), ("revision", ASCENDING)], unique=True)
    evaluations.create_index([("user_id", ASCENDING), ("created_at", DESCENDING)])


def insert_once(document: dict[str, Any]) -> bool:
    """Mirror one committed evaluation. A repeat (same attempt and revision) is a no-op:
    False means the copy was already there."""
    ensure_indexes()
    try:
        _evaluations().insert_one(dict(document))
    except DuplicateKeyError:
        return False
    return True


def find_latest(attempt_id: ObjectId, user_id: ObjectId) -> dict[str, Any] | None:
    """The highest revision of one attempt's evaluation (unique index {attempt_id, revision})."""
    return _evaluations().find_one(
        {"attempt_id": attempt_id, "user_id": user_id}, sort=[("revision", DESCENDING)]
    )


def find_for_user(user_id: ObjectId) -> list[dict[str, Any]]:
    """Every evaluation of the user's attempts, all revisions (index {user_id: 1, created_at: -1}).

    The caller keeps the highest revision per attempt.
    """
    projection = {"_id": 0, "attempt_id": 1, "revision": 1, "result_items": 1, "created_at": 1}
    return list(_evaluations().find({"user_id": user_id}, projection))
