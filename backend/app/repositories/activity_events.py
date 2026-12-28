"""The `activity_events` collection (M01 Ahmed). API-41 writes it; M04 and M12 read it."""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo.collection import Collection

from app.db import get_db

OPENED_EVENTS = ("OPENED", "DOWNLOADED")


def _activity_events() -> Collection:
    return get_db()["activity_events"]


def insert(user_id: ObjectId, resource_id: ObjectId, event: str, at: datetime) -> dict[str, Any]:
    """Append one event. Events are a log: every open or download is its own row."""
    document = {"user_id": user_id, "resource_id": resource_id, "event": event, "at": at}
    result = _activity_events().insert_one(document)
    return {**document, "_id": result.inserted_id}


def opened_resource_ids(user_id: ObjectId, resource_ids: Iterable[ObjectId]) -> set[ObjectId]:
    """Which of `resource_ids` the user has opened or downloaded at least once."""
    query = {
        "user_id": user_id,
        "resource_id": {"$in": list(resource_ids)},
        "event": {"$in": list(OPENED_EVENTS)},
    }
    return set(_activity_events().distinct("resource_id", query))
