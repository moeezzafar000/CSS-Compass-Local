"""The `deletion_ledger` collection (M01). Never holds answer text or other personal content.

A row is REQUESTED until the purge has removed every private record, then DONE. While it is
REQUESTED it also carries the purge worker's bookkeeping (lease, retry count, next retry time,
the last error's class name); DONE removes those again, leaving the six SRS fields. The TTL
index drops a DONE row at `backup_expiry_at`. A REQUESTED row has no `backup_expiry_at`, so the
TTL can never drop a request that is still open.
"""

from datetime import datetime
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.db import get_db

REQUESTED = "REQUESTED"
DONE = "DONE"
_WORKER_FIELDS = ("retry_count", "next_retry_at", "lease_until", "lease_token", "last_error")


def _ledger() -> Collection:
    return get_db()["deletion_ledger"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. A failure is not cached, so the next call retries."""
    _ledger().create_index([("user_id", ASCENDING)])
    _ledger().create_index([("backup_expiry_at", ASCENDING)], expireAfterSeconds=0)
    _ledger().create_index([("state", ASCENDING), ("next_retry_at", ASCENDING)])


def insert(document: dict[str, Any]) -> ObjectId:
    ensure_indexes()
    return _ledger().insert_one(dict(document)).inserted_id


def insert_if_missing(document: dict[str, Any]) -> bool:
    """Restore replay: put back a row an older backup did not have. False: it was there."""
    ensure_indexes()
    try:
        _ledger().insert_one(dict(document))
    except DuplicateKeyError:
        return False
    return True


def delete(request_id: ObjectId) -> None:
    """Only to undo a request whose ledger copy could not be written."""
    _ledger().delete_one({"_id": request_id, "state": REQUESTED})


def find_by_id(request_id: ObjectId) -> dict[str, Any] | None:
    return _ledger().find_one({"_id": request_id})


def find_by_user(user_id: ObjectId) -> list[dict[str, Any]]:
    return list(_ledger().find({"user_id": user_id}))


def claim_next(now: datetime, lease_until: datetime, token: str) -> dict[str, Any] | None:
    """Take the oldest due REQUESTED row that no live worker holds (index {state, next_retry_at}).

    A worker that crashed holding a lease loses it when `lease_until` passes.
    """
    return _ledger().find_one_and_update(
        {
            "state": REQUESTED,
            "next_retry_at": {"$lte": now},
            "$or": [{"lease_until": None}, {"lease_until": {"$lte": now}}],
        },
        {"$set": {"lease_until": lease_until, "lease_token": token}},
        sort=[("next_retry_at", ASCENDING)],
        return_document=ReturnDocument.AFTER,
    )


def mark_done(
    request_id: ObjectId, token: str | None, completed_at: datetime, backup_expiry_at: datetime
) -> bool:
    """REQUESTED -> DONE. With a token, only while that lease is held; None is restore replay."""
    query: dict[str, Any] = {"_id": request_id, "state": REQUESTED}
    if token is not None:
        query["lease_token"] = token
    result = _ledger().update_one(
        query,
        {
            "$set": {
                "state": DONE,
                "completed_at": completed_at,
                "backup_expiry_at": backup_expiry_at,
            },
            "$unset": dict.fromkeys(_WORKER_FIELDS, ""),
        },
    )
    return result.modified_count == 1


def schedule_retry(
    request_id: ObjectId, token: str, retry_count: int, retry_at: datetime, error: str
) -> bool:
    """Give the lease back and make the row due again at `retry_at`. `error` is a class name."""
    result = _ledger().update_one(
        {"_id": request_id, "state": REQUESTED, "lease_token": token},
        {
            "$set": {
                "retry_count": retry_count,
                "next_retry_at": retry_at,
                "last_error": error,
                "lease_until": None,
            },
            "$unset": {"lease_token": ""},
        },
    )
    return result.modified_count == 1
