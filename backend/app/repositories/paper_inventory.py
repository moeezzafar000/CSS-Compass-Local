"""The `paper_inventory` collection (M06, D53): one record per subject and exam year."""

from datetime import datetime
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, ReturnDocument
from pymongo.collection import Collection

from app.db import get_db


def _papers() -> Collection:
    return get_db()["paper_inventory"]


@lru_cache
def ensure_indexes() -> None:
    _papers().create_index([("subject_id", ASCENDING), ("year", ASCENDING)], unique=True)


def upsert(
    subject_id: ObjectId, year: int, fields: dict[str, Any], user_id: ObjectId, now: datetime
) -> dict[str, Any]:
    ensure_indexes()
    return _papers().find_one_and_update(
        {"subject_id": subject_id, "year": year},
        {"$set": {**fields, "updated_at": now, "updated_by": user_id}},
        upsert=True,
        return_document=ReturnDocument.AFTER,
    )


def delete(subject_id: ObjectId, year: int) -> bool:
    return _papers().delete_one({"subject_id": subject_id, "year": year}).deleted_count == 1


def find_for_subject(
    subject_id: ObjectId, from_year: int | None = None, to_year: int | None = None
) -> list[dict[str, Any]]:
    """A subject has one record per year, a few dozen at most. Oldest first."""
    query: dict[str, Any] = {"subject_id": subject_id}
    years = {
        op: value for op, value in (("$gte", from_year), ("$lte", to_year)) if value is not None
    }
    if years:
        query["year"] = years
    return list(_papers().find(query).sort("year", ASCENDING))
