"""The `topics` collection.

Owner: M02 Malik. M04 and M13 added only these read functions (docs/modules/M04.md, decision D8).
"""

from collections.abc import Iterable
from typing import Any

from bson import ObjectId
from pymongo.collection import Collection

from app.db import get_db


def _topics() -> Collection:
    return get_db()["topics"]


def find_by_subject_ordered(subject_id: ObjectId, syllabus_version: str) -> list[dict[str, Any]]:
    """Topics of one subject's current syllabus, in syllabus order.

    Uses the prefix of the unique index {subject_id: 1, code: 1, syllabus_version: 1}.
    """
    query = {"subject_id": subject_id, "syllabus_version": syllabus_version}
    projection = {"subject_id": 1, "code": 1, "name": 1, "display_order": 1}
    return list(_topics().find(query, projection).sort([("display_order", 1), ("_id", 1)]))


def find_by_ids(topic_ids: Iterable[Any]) -> list[dict[str, Any]]:
    """M13: topic names for a page of lectures; T5 mock papers read the codes. Uses the _id
    index."""
    return list(_topics().find({"_id": {"$in": list(topic_ids)}}, {"name": 1, "code": 1}))


def find_subject_ids(topic_ids: Iterable[Any]) -> dict[Any, Any]:
    """M06: topic id -> the subject it belongs to, for the topics that exist."""
    rows = _topics().find({"_id": {"$in": list(topic_ids)}}, {"subject_id": 1})
    return {row["_id"]: row["subject_id"] for row in rows}


def find_listed(subject_id: ObjectId | None, parent_id: ObjectId | None) -> list[dict[str, Any]]:
    """API-08: topics of one subject and/or one parent topic, in syllabus order."""
    query: dict[str, Any] = {}
    if subject_id is not None:
        query["subject_id"] = subject_id
    if parent_id is not None:
        query["parent_id"] = parent_id
    projection = {
        "subject_id": 1,
        "parent_id": 1,
        "code": 1,
        "name": 1,
        "available_content_count": 1,
    }
    return list(_topics().find(query, projection).sort([("display_order", 1), ("_id", 1)]))


def find_by_id(topic_id: ObjectId) -> dict[str, Any] | None:
    """M08 (API-25): the topic a student asks about, with its subject. Uses the _id index."""
    return _topics().find_one({"_id": topic_id}, {"subject_id": 1, "code": 1, "name": 1})


def find_child_names(parent_id: ObjectId, limit: int) -> list[str]:
    """M06: names of a topic's direct sub-topics in syllabus order. Uses the parent_id index."""
    rows = (
        _topics()
        .find({"parent_id": parent_id}, {"name": 1})
        .sort([("display_order", 1), ("_id", 1)])
        .limit(limit)
    )
    return [row["name"] for row in rows]


# --- M10 catalogue admin (D54) -----------------------------------------------------------


def find_by_code(subject_id: ObjectId, code: str, syllabus_version: str) -> dict[str, Any] | None:
    query = {"subject_id": subject_id, "code": code, "syllabus_version": syllabus_version}
    return _topics().find_one(query, {"_id": 1})


def insert(document: dict[str, Any]) -> ObjectId:
    """Raises DuplicateKeyError when the code is taken in this subject and syllabus."""
    return _topics().insert_one(document).inserted_id


def update(topic_id: ObjectId, fields: dict[str, Any]) -> bool:
    return _topics().update_one({"_id": topic_id}, {"$set": fields}).matched_count == 1
