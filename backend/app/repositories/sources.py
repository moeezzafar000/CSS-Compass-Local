"""The `sources` collection (M02): where each study resource comes from."""

from collections.abc import Iterable
from typing import Any

from bson import ObjectId
from pymongo.collection import Collection

from app.db import get_db


def _sources() -> Collection:
    return get_db()["sources"]


def find_by_ids(source_ids: Iterable[ObjectId]) -> list[dict[str, Any]]:
    return list(_sources().find({"_id": {"$in": list(source_ids)}}))


def find_by_id(source_id: ObjectId) -> dict[str, Any] | None:
    return _sources().find_one({"_id": source_id})


def find_all() -> list[dict[str, Any]]:
    """Every source, by title. The collection is small (loaded from files or added by admins)."""
    return list(_sources().find().sort([("title", 1), ("_id", 1)]))


# --- M10 catalogue admin (D54) -----------------------------------------------------------


def insert(document: dict[str, Any]) -> ObjectId:
    return _sources().insert_one(document).inserted_id


def update(source_id: ObjectId, fields: dict[str, Any]) -> bool:
    return _sources().update_one({"_id": source_id}, {"$set": fields}).matched_count == 1
