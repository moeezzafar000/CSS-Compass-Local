"""The `worker_state` collection (M11): one document, `_id: "worker"`, with its last heartbeat."""

from datetime import datetime

from app.db import get_db

_WORKER_ID = "worker"


def record_heartbeat(now: datetime) -> None:
    get_db()["worker_state"].update_one(
        {"_id": _WORKER_ID}, {"$set": {"heartbeat_at": now}}, upsert=True
    )


def find_heartbeat() -> datetime | None:
    document = get_db()["worker_state"].find_one({"_id": _WORKER_ID}, {"heartbeat_at": 1})
    return document["heartbeat_at"] if document else None


def mongodb_version() -> str:
    """Also proves the server answers. Raises a PyMongo error when it does not."""
    return get_db().command("buildInfo")["version"]
