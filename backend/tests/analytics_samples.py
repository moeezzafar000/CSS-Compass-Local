"""Synthetic M12 data in the contract shape (made-up ids, no real answers)."""

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId

from app.repositories import analytics

COLLECTIONS = ("attempts", "evaluations", "activity_events", "topics", "subjects")


def reset(db) -> None:
    # Emptied rather than dropped: less file churn for a mongod with a low open-file limit.
    for name in COLLECTIONS:
        db[name].delete_many({})
    analytics.ensure_indexes.cache_clear()
    analytics.ensure_indexes()


def attempt(
    db,
    user_id: ObjectId,
    *,
    status: str = "COMPLETED",
    started_at: datetime = datetime(2026, 12, 7, 6, tzinfo=UTC),
    submitted_at: datetime | None = datetime(2026, 12, 7, 7, tzinfo=UTC),
    **extra: Any,
) -> ObjectId:
    document = {
        "user_id": user_id,
        "status": status,
        "started_at": started_at,
        "submitted_at": submitted_at,
        **extra,
    }
    return db.attempts.insert_one(document).inserted_id


def event(db, user_id: ObjectId, resource_id: ObjectId, name: str, at: datetime) -> None:
    db.activity_events.insert_one(
        {"user_id": user_id, "resource_id": resource_id, "event": name, "at": at}
    )


def resource(db, title: str, status: str = "PUBLISHED") -> ObjectId:
    return db.resources.insert_one({"title": title, "status": status}).inserted_id
