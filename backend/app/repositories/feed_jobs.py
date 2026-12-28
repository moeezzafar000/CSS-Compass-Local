"""The `feed_jobs` collection (M07): admin-triggered feed imports.

`active` is true while a job is QUEUED or RUNNING; a partial unique index allows one active
job per source (MongoDB 6.0: the partial filter uses equality only).
"""

from datetime import datetime
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING, ReturnDocument
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.db import get_db


def _jobs() -> Collection:
    return get_db()["feed_jobs"]


@lru_cache
def ensure_indexes() -> None:
    _jobs().create_index(
        [("source_id", ASCENDING)], unique=True, partialFilterExpression={"active": True}
    )
    _jobs().create_index([("state", ASCENDING), ("lease_until", ASCENDING)])


def create_active(document: dict[str, Any]) -> ObjectId | None:
    """Returns the job id, or None when this source already has an active job."""
    ensure_indexes()
    try:
        return _jobs().insert_one({**document, "active": True}).inserted_id
    except DuplicateKeyError:
        return None


def find_by_id(job_id: ObjectId) -> dict[str, Any] | None:
    return _jobs().find_one({"_id": job_id})


def find_active(source_id: ObjectId) -> dict[str, Any] | None:
    return _jobs().find_one({"source_id": source_id, "active": True})


def start(job_id: ObjectId, now: datetime, lease_until: datetime) -> dict[str, Any] | None:
    """QUEUED -> RUNNING. None if someone else already took it."""
    return _jobs().find_one_and_update(
        {"_id": job_id, "state": "QUEUED"},
        {
            "$set": {
                "state": "RUNNING",
                "started_at": now,
                "updated_at": now,
                "lease_until": lease_until,
            }
        },
        return_document=ReturnDocument.AFTER,
    )


def finish(job_id: ObjectId, changes: dict[str, Any]) -> None:
    _jobs().update_one({"_id": job_id}, {"$set": {**changes, "active": False}})


def latest_success(source_id: ObjectId) -> dict[str, Any] | None:
    return _jobs().find_one(
        {"source_id": source_id, "state": "DONE"}, sort=[("finished_at", DESCENDING)]
    )


def latest(source_id: ObjectId) -> dict[str, Any] | None:
    return _jobs().find_one({"source_id": source_id}, sort=[("created_at", DESCENDING)])
