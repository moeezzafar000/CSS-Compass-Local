"""The `resources` collection. Owned by M02; these are the M10 admin writes."""

from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.collection import Collection
from pymongo.errors import OperationFailure

from app.db import get_db, indexes
from app.repositories import _guarded, _paging


class TextIndexMissingError(Exception):
    """A `$text` search ran while the text index was being replaced or built (A1.17)."""


def _resources() -> Collection:
    return get_db()["resources"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. A failure is not cached, so the next call retries."""
    indexes.create(_resources(), indexes.RESOURCES_TEXT_KEYS, **indexes.RESOURCES_TEXT)
    _resources().create_index([("status", ASCENDING), ("subject_id", ASCENDING), ("type", 1)])
    _resources().create_index([("topic_ids", ASCENDING), ("status", ASCENDING)])


def insert(document: dict[str, Any]) -> ObjectId:
    ensure_indexes()
    return _resources().insert_one(dict(document)).inserted_id


def find_by_id(resource_id: ObjectId) -> dict[str, Any] | None:
    return _resources().find_one({"_id": resource_id})


def guarded_update(
    resource_id: ObjectId,
    expected_revision: int,
    allowed_statuses: Iterable[str],
    changes: dict[str, Any],
) -> dict[str, Any] | None:
    return _guarded.update(_resources(), resource_id, expected_revision, allowed_statuses, changes)


def find_admin_page(
    status: str | None, resource_type: str | None, skip: int, limit: int, q: str=""
) -> tuple[list[dict[str, Any]], int]:
    """M10 admin list (API-42): every status, without the Markdown bodies."""
    query = {k: v for k, v in (("status", status), ("type", resource_type)) if v is not None}
    if q.strip():
        import re
        query["title"]=re.compile(re.escape(q.strip()),re.I)
    return _paging.find_page(_resources(), query, skip, limit, {"body_markdown": 0})


def find_published_by_topics(topic_ids: Iterable[ObjectId]) -> list[dict[str, Any]]:
    """M04: PUBLISHED resources tagged with any of `topic_ids` (index {topic_ids: 1, status: 1})."""
    query = {"topic_ids": {"$in": list(topic_ids)}, "status": "PUBLISHED"}
    return list(_resources().find(query, {"body_markdown": 0}))


def published_ids_by_subject(subject_ids: list[ObjectId]) -> dict[ObjectId, set[ObjectId]]:
    """M01 FR-004: ids of PUBLISHED resources per subject (the catalogue denominator)."""
    pipeline: list[dict[str, Any]] = [
        {"$match": {"status": "PUBLISHED", "subject_id": {"$in": subject_ids}}},
        {"$group": {"_id": "$subject_id", "resource_ids": {"$addToSet": "$_id"}}},
    ]
    return {row["_id"]: set(row["resource_ids"]) for row in _resources().aggregate(pipeline)}


def find_published_videos(
    subject_id: ObjectId | None, topic_id: ObjectId | None, skip: int, limit: int
) -> tuple[list[dict[str, Any]], int]:
    """M13: PUBLISHED VIDEO resources, optionally of one subject or tagged with one topic."""
    query: dict[str, Any] = {"status": "PUBLISHED", "type": "VIDEO"}
    if subject_id is not None:
        query["subject_id"] = subject_id
    if topic_id is not None:
        query["topic_ids"] = topic_id
    return _paging.find_page(_resources(), query, skip, limit, {"body_markdown": 0})


def find_published_video(resource_id: ObjectId) -> dict[str, Any] | None:
    """M13: one PUBLISHED VIDEO resource, or None."""
    query = {"_id": resource_id, "status": "PUBLISHED", "type": "VIDEO"}
    return _resources().find_one(query, {"body_markdown": 0})


_BY_RELEVANCE = [
    ("score", {"$meta": "textScore"}),
    ("updated_at", DESCENDING),
    ("_id", DESCENDING),
]


def find_published_page(
    filters: dict[str, Any], skip: int, limit: int
) -> tuple[list[dict[str, Any]], int]:
    """API-09: PUBLISHED resources matching `filters`, without bodies. Newest change first;
    with a `$text` search (titles and note text), best match first, then newest."""
    sort = (
        _BY_RELEVANCE
        if "$text" in filters
        else ([("year", -1), ("_id", 1)] if filters.get("type") == "PAPER" else None)
    )
    try:
        return _paging.find_page(
            _resources(),
            {**filters, "status": "PUBLISHED"},
            skip,
            limit,
            {"body_markdown": 0},
            sort=sort,
        )
    except OperationFailure as exc:
        if "$text" in filters and exc.code == indexes.INDEX_NOT_FOUND:
            raise TextIndexMissingError from exc
        raise


def find_published(resource_id: ObjectId) -> dict[str, Any] | None:
    """API-10, API-11, API-12: one PUBLISHED resource with its body, or None."""
    return _resources().find_one({"_id": resource_id, "status": "PUBLISHED"})


def find_published_by_ids(resource_ids: Iterable[ObjectId]) -> list[dict[str, Any]]:
    query = {"_id": {"$in": list(resource_ids)}, "status": "PUBLISHED"}
    return list(_resources().find(query, {"body_markdown": 0}))


# M08: only PUBLISHED resources with team-entered text are searchable. VIDEO rows are links, and a
# PAPER entry lists what was asked: it matches questions well and explains nothing.
_SEARCHABLE = {
    "expert_checked": {"$ne": False},
    "catalogue_reference": {"$ne": True},
    "status": "PUBLISHED",
    "type": {"$nin": ["VIDEO", "PAPER"]},
    "$or": [{"body_markdown": {"$type": "string"}}, {"file_text": {"$type": "string"}}],
}
_SEARCH_FIELDS = {
    "revision": 1,
    "title": 1,
    "type": 1,
    "subject_id": 1,
    "topic_ids": 1,
    "source_id": 1,
}


def catalogue_articles(filters: dict[str, Any]) -> list[dict[str, Any]]:
    """Published source links are discovery metadata, never evidence on their own."""
    query = {**filters, "status": "PUBLISHED", "type": "ARTICLE",
             "catalogue_reference": True, "expert_checked": {"$ne": False}}
    return list(_resources().find(query, {"title": 1, "canonical_url": 1}))


def find_searchable(filters: dict[str, Any]) -> list[dict[str, Any]]:
    """M08: searchable resources matching `filters` (subject_id / topic_ids), without bodies."""
    return list(_resources().find({**filters, **_SEARCHABLE}, _SEARCH_FIELDS))


def find_searchable_bodies(resource_ids: Iterable[ObjectId]) -> list[dict[str, Any]]:
    """M08: the same resources with their Markdown body and PDF text, for chunking."""
    query = {"_id": {"$in": list(resource_ids)}, **_SEARCHABLE}
    projection = {"revision": 1, "body_markdown": 1, "file_text": 1, "source_id": 1}
    return list(_resources().find(query, projection))


def paper_outlines(subject_id: ObjectId, from_year: int | None, to_year: int | None):
    query = {
        "subject_id": subject_id,
        "type": "PAPER",
        "status": "PUBLISHED",
        "paper_tags.0": {"$exists": True},
    }
    for paper in _resources().find(query, {"paper_tags": 1, "year": 1}):
        year = paper["year"]
        if (from_year and year < from_year) or (to_year and year > to_year):
            continue
        for tag in paper["paper_tags"]:
            yield year, tag["number"], tag["topics"]
