"""One-document state changes. We assume a standalone server, so there are no transactions."""

from collections.abc import Iterable
from typing import Any

from bson import ObjectId
from pymongo import ReturnDocument
from pymongo.collection import Collection


def update(
    collection: Collection,
    document_id: ObjectId,
    expected_revision: int,
    allowed_statuses: Iterable[str],
    changes: dict[str, Any],
) -> dict[str, Any] | None:
    """Apply `changes` and bump the revision, only if nobody moved the document first."""
    return collection.find_one_and_update(
        {
            "_id": document_id,
            "revision": expected_revision,
            "status": {"$in": list(allowed_statuses)},
        },
        {"$set": changes, "$inc": {"revision": 1}},
        return_document=ReturnDocument.AFTER,
    )
