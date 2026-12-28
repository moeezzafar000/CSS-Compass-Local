"""Every MongoDB index in one place (API Contracts doc, "MongoDB collections and indexes").

`ensure_all` is safe to run again and again: `create_index` with an identical definition does
nothing. Per-repository `ensure_indexes` functions stay as a safety net and must declare the
same definitions (tests/test_indexes.py checks this).

MongoDB 6.0 rules: a partialFilterExpression may only use equality (no $in, $or, $ne), so
"active rows only" indexes filter on `{active: true}`. No compound wildcard indexes (7.0+).

Text indexes: MongoDB allows one per collection (6.0 and 8.0 alike), and creating a different
one beside it fails with IndexOptionsConflict. So `create` first drops any other text index on
the collection, then builds the wanted one. A text index changes only under a new name (for
example `resources_text_v2`), so an old database is upgraded on its next start (A1.17, D26).
"""

from dataclasses import dataclass, field
from typing import Any

from pymongo import ASCENDING, DESCENDING, TEXT
from pymongo.collection import Collection
from pymongo.database import Database
from pymongo.errors import OperationFailure

from app.db import get_db

AUDIT_RETENTION_SECONDS = 180 * 24 * 60 * 60
INDEX_NOT_FOUND = 27  # MongoDB error code

# M02 library search (FR-010): titles and note text, a title word counting ten times as much.
# Replaces the title-only `title_text` index of earlier versions (A1.17). v3 also reads the text
# taken from an uploaded PDF (`file_text`), at the same low weight as a note.
RESOURCES_TEXT = {
    "name": "resources_text_v3",
    "weights": {"title": 10, "body_markdown": 1, "file_text": 1},
    "default_language": "english",
}
RESOURCES_TEXT_KEYS = [("title", TEXT), ("body_markdown", TEXT), ("file_text", TEXT)]

Keys = list[tuple[str, int | str]]


@dataclass(frozen=True)
class IndexSpec:
    collection: str
    keys: Keys
    options: dict[str, Any] = field(default_factory=dict)


def _i(collection: str, keys: Keys, **options: Any) -> IndexSpec:
    return IndexSpec(collection, keys, options)


ACTIVE = {"active": True}

INDEXES: tuple[IndexSpec, ...] = (
    # M01
    _i("users", [("email_normalized", ASCENDING)], unique=True),
    _i("users", [("status", ASCENDING), ("role", ASCENDING)]),
    _i("sessions", [("token_hash", ASCENDING)], unique=True),
    _i("sessions", [("expires_at", ASCENDING)], expireAfterSeconds=0),
    _i("sessions", [("user_id", ASCENDING)]),
    _i("consents", [("user_id", ASCENDING), ("purpose", ASCENDING)]),
    _i("deletion_ledger", [("user_id", ASCENDING)]),
    _i("deletion_ledger", [("backup_expiry_at", ASCENDING)], expireAfterSeconds=0),
    _i("deletion_ledger", [("state", ASCENDING), ("next_retry_at", ASCENDING)]),  # purge claim
    _i("activity_events", [("user_id", ASCENDING), ("at", DESCENDING)]),
    _i("activity_events", [("resource_id", ASCENDING)]),
    _i("activity_events", [("at", ASCENDING)]),  # M12
    # M04 recommendation records (A1.19): one per distinct answer per student, newest first
    _i(
        "recommendation_snapshots",
        [("user_id", ASCENDING), ("fingerprint", ASCENDING)],
        unique=True,
    ),
    _i("recommendation_snapshots", [("user_id", ASCENDING), ("created_at", DESCENDING)]),
    # M02
    _i("subjects", [("code", ASCENDING), ("syllabus_version", ASCENDING)], unique=True),
    _i(
        "topics",
        [("subject_id", ASCENDING), ("code", ASCENDING), ("syllabus_version", ASCENDING)],
        unique=True,
    ),
    _i("topics", [("parent_id", ASCENDING)]),
    _i("sources", [("source_kind", ASCENDING)]),
    _i("resources", RESOURCES_TEXT_KEYS, **RESOURCES_TEXT),
    _i("resources", [("status", ASCENDING), ("subject_id", ASCENDING), ("type", ASCENDING)]),
    _i("resources", [("topic_ids", ASCENDING), ("status", ASCENDING)]),
    _i("bookmarks", [("user_id", ASCENDING), ("resource_id", ASCENDING)], unique=True),
    _i("bookmarks", [("user_id", ASCENDING), ("created_at", DESCENDING)]),
    # M08
    _i(
        "resource_chunks",
        [
            ("resource_id", ASCENDING),
            ("revision", ASCENDING),
            ("chunk_no", ASCENDING),
            ("model_hash", ASCENDING),
        ],
        unique=True,
    ),
    # M06 (D53)
    _i("paper_inventory", [("subject_id", ASCENDING), ("year", ASCENDING)], unique=True),
    # M10
    _i("question_versions", [("question_id", ASCENDING), ("version", ASCENDING)], unique=True),
    _i(
        "question_versions",
        [("status", ASCENDING), ("subject_id", ASCENDING), ("type", ASCENDING)],
    ),
    _i("question_versions", [("topic_ids", ASCENDING), ("status", ASCENDING)]),
    _i(
        "review_requests",
        [("attempt_id", ASCENDING), ("question_ids", ASCENDING)],
        unique=True,
        partialFilterExpression=ACTIVE,
    ),
    _i("review_requests", [("state", ASCENDING), ("created_at", ASCENDING)]),
    # M05
    _i("rubric_versions", [("rubric_id", ASCENDING), ("version", ASCENDING)], unique=True),
    _i("rubric_versions", [("status", ASCENDING), ("question_type", ASCENDING)]),
    # M03 and M09 (M12 added the started_at and submitted_at indexes)
    _i("attempts", [("user_id", ASCENDING), ("started_at", DESCENDING)]),
    _i("attempts", [("status", ASCENDING), ("lease_until", ASCENDING)]),
    _i(
        "attempts",
        [("user_id", ASCENDING), ("subject_id", ASCENDING)],
        unique=True,
        partialFilterExpression=ACTIVE,
    ),
    _i("attempts", [("started_at", ASCENDING)]),
    _i("attempts", [("submitted_at", ASCENDING)]),
    _i("attempts", [("mirror_pending", ASCENDING)]),  # M09 mirror recovery
    _i("evaluations", [("attempt_id", ASCENDING), ("revision", ASCENDING)], unique=True),
    _i("evaluations", [("user_id", ASCENDING), ("created_at", DESCENDING)]),
    # M07
    _i("articles", [("canonical_url", ASCENDING)], unique=True),
    _i(
        "articles",
        [("status", ASCENDING), ("categories", ASCENDING), ("published_at", DESCENDING)],
    ),
    _i("articles", [("title_norm", ASCENDING)]),  # FR-037 same-headline note
    _i(
        "feed_jobs",
        [("source_id", ASCENDING)],
        unique=True,
        partialFilterExpression=ACTIVE,
    ),
    _i("feed_jobs", [("state", ASCENDING), ("lease_until", ASCENDING)]),
    # M11
    _i("audit_events", [("entity_id", ASCENDING), ("at", DESCENDING)]),
    _i("audit_events", [("at", ASCENDING)], expireAfterSeconds=AUDIT_RETENTION_SECONDS),
)


def collection_names() -> list[str]:
    return sorted({spec.collection for spec in INDEXES})


def _is_text(keys: Any) -> bool:
    return any(direction == TEXT for _, direction in keys)


def drop_other_text_indexes(collection: Collection, keep: str) -> list[str]:
    """Drop every text index on `collection` not named `keep`. Returns the names dropped.

    Another process may drop the same index first; that is not an error.
    """
    dropped = []
    for name, info in collection.index_information().items():
        if name == keep or not _is_text(info["key"]):
            continue
        try:
            collection.drop_index(name)
        except OperationFailure as exc:
            if exc.code != INDEX_NOT_FOUND:
                raise
        dropped.append(name)
    return dropped


def create(collection: Collection, keys: Keys, **options: Any) -> None:
    """`create_index`, except that a text index first replaces any other text index.

    Between the drop and the end of the build a `$text` query fails (IndexNotFound); the
    library search turns that into a 503 "try again" (services/materials.py).
    """
    if _is_text(keys):
        drop_other_text_indexes(collection, options["name"])
    collection.create_index(keys, **options)


def ensure_all(db: Database | None = None) -> int:
    """Create every index. Returns how many definitions were applied."""
    database = db if db is not None else get_db()
    for spec in INDEXES:
        create(database[spec.collection], spec.keys, **spec.options)
    return len(INDEXES)
