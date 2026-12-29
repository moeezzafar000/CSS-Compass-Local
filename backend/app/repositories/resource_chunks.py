"""The `resource_chunks` collection (M08): token-bounded pieces of published resource text,
each with its MiniLM vector, so the assistant can search approved material (SRS 4.9.3).

A chunk belongs to one `(resource_id, revision, model_hash)`. `model_hash` names the encoder
and the chunking settings, so changing either makes old chunks stale instead of wrong.
"""

from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING
from pymongo.collection import Collection

from app.db import get_db

KEYS = [
    ("resource_id", ASCENDING),
    ("revision", ASCENDING),
    ("chunk_no", ASCENDING),
    ("model_hash", ASCENDING),
]


def _chunks() -> Collection:
    return get_db()["resource_chunks"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. A failure is not cached, so the next call retries."""
    _chunks().create_index(KEYS, unique=True)


def replace_for_resource(
    resource_id: ObjectId, revision: int, model_hash: str, chunks: list[dict[str, Any]]
) -> None:
    """Drop every chunk of `resource_id`, then insert `chunks` for this revision and model.

    Two writes without a transaction: a crash in between leaves the resource with no chunks,
    which the next sync repairs. Search never mixes revisions, so a reader sees old or new.
    """
    ensure_indexes()
    _chunks().delete_many({"resource_id": resource_id})
    if chunks:
        documents = [
            {**chunk, "resource_id": resource_id, "revision": revision, "model_hash": model_hash}
            for chunk in chunks
        ]
        _chunks().insert_many(documents, ordered=True)


def indexed_versions(model_hash: str) -> dict[ObjectId, int]:
    """resource_id -> revision for every resource that has chunks under `model_hash`."""
    pipeline = [
        {"$match": {"model_hash": model_hash}},
        {"$group": {"_id": "$resource_id", "revision": {"$max": "$revision"}}},
    ]
    return {row["_id"]: row["revision"] for row in _chunks().aggregate(pipeline)}


def delete_for_resources(resource_ids: Iterable[ObjectId]) -> int:
    ids = list(resource_ids)
    if not ids:
        return 0
    return _chunks().delete_many({"resource_id": {"$in": ids}}).deleted_count


def delete_other_models(model_hash: str) -> int:
    """Chunks built with another encoder or chunking setting can never match a query."""
    return _chunks().delete_many({"model_hash": {"$ne": model_hash}}).deleted_count


def find_for_resources(
    versions: dict[ObjectId, int], model_hash: str, *, metadata_only: bool = False
) -> list[dict[str, Any]]:
    """Chunks of the given resources, only at the given revision and model, in order."""
    if not versions:
        return []
    query = {"resource_id": {"$in": list(versions)}, "model_hash": model_hash}
    fields = {"resource_id": 1, "revision": 1, "field": 1} if metadata_only else None
    rows = _chunks().find(query, fields).sort([("resource_id", ASCENDING), ("chunk_no", ASCENDING)])
    return [row for row in rows if versions.get(row["resource_id"]) == row["revision"]]
