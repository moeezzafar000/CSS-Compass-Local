"""The `subjects` collection.

Owner: M02 Malik. M04 added the first read functions (docs/modules/M04.md, decision D8).
The collection has about six rows, so no index is needed.
"""

from collections.abc import Iterable
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING
from pymongo.collection import Collection

from app.db import get_db

_FIELDS = {"code": 1, "name": 1, "group": 1, "syllabus_version": 1, "display_order": 1}


def _subjects() -> Collection:
    return get_db()["subjects"]


def find_by_id(subject_id: ObjectId) -> dict[str, Any] | None:
    return _subjects().find_one({"_id": subject_id}, _FIELDS)


def find_by_ids_ordered(subject_ids: Iterable[ObjectId]) -> list[dict[str, Any]]:
    query = {"_id": {"$in": list(subject_ids)}}
    return list(_subjects().find(query, _FIELDS).sort([("display_order", ASCENDING), ("_id", 1)]))


def find_all_ordered() -> list[dict[str, Any]]:
    """M07: the few subjects, to name the ones a news category belongs to."""
    return list(_subjects().find({}, _FIELDS).sort([("display_order", ASCENDING), ("_id", 1)]))


def find_compulsory_ordered() -> list[dict[str, Any]]:
    query = {"group": "COMPULSORY"}
    return list(_subjects().find(query, _FIELDS).sort([("display_order", ASCENDING), ("_id", 1)]))


def find_listed(group: str | None) -> list[dict[str, Any]]:
    """API-07: subjects with their content count, optionally of one group."""
    query = {"group": group} if group else {}
    projection = {**_FIELDS, "available_content_count": 1}
    cursor = _subjects().find(query, projection)
    return list(cursor.sort([("display_order", ASCENDING), ("_id", 1)]))


# --- M10 catalogue admin (D54) -----------------------------------------------------------


def find_by_code(code: str, syllabus_version: str) -> dict[str, Any] | None:
    return _subjects().find_one({"code": code, "syllabus_version": syllabus_version}, _FIELDS)


def insert(document: dict[str, Any]) -> ObjectId:
    """Raises DuplicateKeyError when the code is taken for this syllabus (unique index)."""
    return _subjects().insert_one(document).inserted_id


def update(subject_id: ObjectId, fields: dict[str, Any]) -> bool:
    return _subjects().update_one({"_id": subject_id}, {"$set": fields}).matched_count == 1
