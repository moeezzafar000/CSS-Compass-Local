"""The `rubric_versions` collection (M05). One document per version of a rubric.

`rubric_id` groups the versions of one rubric; {rubric_id, version} is unique. A published
version is never edited: a revision inserts version n+1 as a new DRAFT.
"""

from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.db import get_db
from app.repositories import _guarded, _paging


class DuplicateVersionError(Exception):
    pass


def _rubrics() -> Collection:
    return get_db()["rubric_versions"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. The same definitions as app/db/indexes.py (M11)."""
    _rubrics().create_index([("rubric_id", ASCENDING), ("version", ASCENDING)], unique=True)
    _rubrics().create_index([("status", ASCENDING), ("question_type", ASCENDING)])


def insert(document: dict[str, Any]) -> ObjectId:
    # The unique {rubric_id, version} index is what stops two revisions both winning.
    ensure_indexes()
    try:
        return _rubrics().insert_one(dict(document)).inserted_id
    except DuplicateKeyError as exc:
        raise DuplicateVersionError from exc


def find_by_id(version_id: ObjectId) -> dict[str, Any] | None:
    return _rubrics().find_one({"_id": version_id})


def guarded_update(
    version_id: ObjectId,
    expected_revision: int,
    allowed_statuses: Iterable[str],
    changes: dict[str, Any],
) -> dict[str, Any] | None:
    return _guarded.update(_rubrics(), version_id, expected_revision, allowed_statuses, changes)


_SUMMARY_FIELDS = {
    name: 1
    for name in (
        "rubric_id",
        "version",
        "question_type",
        "title",
        "subject_id",
        "status",
        "concepts.id",
        "human_criteria.id",
        "updated_at",
    )
}


def find_page(
    status: str | None,
    question_type: str | None,
    subject_id: ObjectId | None,
    skip: int,
    limit: int,
) -> tuple[list[dict[str, Any]], int]:
    filters = (("status", status), ("question_type", question_type), ("subject_id", subject_id))
    query = {k: v for k, v in filters if v is not None}
    return _paging.find_page(_rubrics(), query, skip, limit, _SUMMARY_FIELDS)


def latest_version(rubric_id: ObjectId) -> int:
    newest = _rubrics().find_one(
        {"rubric_id": rubric_id}, {"version": 1}, sort=[("version", DESCENDING)]
    )
    return newest["version"] if newest else 0


def find_by_ids(version_ids: Iterable[ObjectId]) -> list[dict[str, Any]]:
    """Added by M03: rubric versions to freeze into a new attempt's snapshots."""
    return list(_rubrics().find({"_id": {"$in": list(version_ids)}}))
