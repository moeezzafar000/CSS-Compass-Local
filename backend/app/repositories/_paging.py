"""One page of a list, newest change first."""

from typing import Any

from pymongo import DESCENDING
from pymongo.collection import Collection


def find_page(
    collection: Collection,
    query: dict[str, Any],
    skip: int,
    limit: int,
    projection: dict[str, int] | None = None,
    sort: list[tuple[str, Any]] | None = None,
) -> tuple[list[dict[str, Any]], int]:
    cursor = collection.find(query, projection)
    # _id breaks ties, so items never jump between pages.
    cursor = cursor.sort(sort or [("updated_at", DESCENDING), ("_id", DESCENDING)])
    return list(cursor.skip(skip).limit(limit)), collection.count_documents(query)
