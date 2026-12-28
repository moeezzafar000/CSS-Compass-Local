"""The `articles` collection (M07): feed metadata and manual entries. Metadata only."""

from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.db import get_db
from app.repositories import _guarded


def _articles() -> Collection:
    return get_db()["articles"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. A failure is not cached, so the next call retries."""
    _articles().create_index([("canonical_url", ASCENDING)], unique=True)
    _articles().create_index(
        [("status", ASCENDING), ("categories", ASCENDING), ("published_at", DESCENDING)]
    )
    _articles().create_index([("title_norm", ASCENDING)])


def insert(document: dict[str, Any]) -> ObjectId | None:
    """Returns the new id, or None when the canonical URL is already stored."""
    ensure_indexes()
    try:
        return _articles().insert_one(dict(document)).inserted_id
    except DuplicateKeyError:
        return None


def find_by_id(article_id: ObjectId) -> dict[str, Any] | None:
    return _articles().find_one({"_id": article_id})


def first_with_title(title_norm: str, exclude: ObjectId | None = None) -> ObjectId | None:
    """The oldest stored item with this normalised headline, from any source, or None."""
    query: dict[str, Any] = {"title_norm": title_norm}
    if exclude is not None:
        query["_id"] = {"$ne": exclude}
    found = _articles().find_one(
        query, {"_id": 1}, sort=[("created_at", ASCENDING), ("_id", ASCENDING)]
    )
    return found["_id"] if found else None


def find_names(article_ids: Iterable[ObjectId]) -> dict[ObjectId, dict[str, Any]]:
    """Headline, source name and status of each listed item, for the admin "same headline" note."""
    ids = list(set(article_ids))
    if not ids:
        return {}
    cursor = _articles().find({"_id": {"$in": ids}}, {"title": 1, "source_name": 1, "status": 1})
    return {d["_id"]: d for d in cursor}


def guarded_update(
    article_id: ObjectId,
    expected_revision: int,
    allowed_statuses: Iterable[str],
    changes: dict[str, Any],
) -> dict[str, Any] | None:
    return _guarded.update(_articles(), article_id, expected_revision, allowed_statuses, changes)


def _page(query: dict[str, Any], skip: int, limit: int) -> tuple[list[dict[str, Any]], int]:
    cursor = _articles().find(query).sort([("published_at", DESCENDING), ("_id", DESCENDING)])
    return list(cursor.skip(skip).limit(limit)), _articles().count_documents(query)


def find_published_page(
    category: str | None, skip: int, limit: int, any_of: list[str] | None = None
) -> tuple[list[dict[str, Any]], int]:
    """API-23: PUBLISHED only, newest source date first (index status/categories/published_at).

    `any_of` keeps items in at least one of these categories (a subject's categories, D46).
    """
    query: dict[str, Any] = {"status": "PUBLISHED"}
    wanted = [category] if category is not None else any_of
    if category is not None and any_of is not None:
        wanted = [category] if category in any_of else []  # both filters must hold
    if wanted is not None:
        query["categories"] = {"$in": wanted}
    return _page(query, skip, limit)


def find_admin_page(
    status: str | None, category: str | None, skip: int, limit: int
) -> tuple[list[dict[str, Any]], int]:
    query: dict[str, Any] = {}
    if status is not None:
        query["status"] = status
    if category is not None:
        query["categories"] = category
    return _page(query, skip, limit)
