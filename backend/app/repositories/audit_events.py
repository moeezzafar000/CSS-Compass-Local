"""The `audit_events` collection. Owned by M11; M10 only appends. No answer text or secrets."""

from functools import lru_cache
from typing import Any

from pymongo import ASCENDING, DESCENDING
from pymongo.collection import Collection

from app.db import get_db

RETENTION_SECONDS = 180 * 24 * 60 * 60


def _events() -> Collection:
    return get_db()["audit_events"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. A failure is not cached, so the next call retries."""
    _events().create_index([("entity_id", ASCENDING), ("at", DESCENDING)])
    _events().create_index([("at", ASCENDING)], expireAfterSeconds=RETENTION_SECONDS)


def insert(event: dict[str, Any]) -> None:
    ensure_indexes()
    _events().insert_one(dict(event))
