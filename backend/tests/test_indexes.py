"""app/db/indexes.py is the single list of indexes; the per-repository ones must agree."""

from app.db import indexes
from app.repositories import (
    analytics,
    attempts,
    audit_events,
    bookmarks,
    consents,
    deletion_ledger,
    evaluations,
    paper_inventory,
    question_versions,
    recommendation_snapshots,
    resource_chunks,
    resources,
    sessions,
    users,
)

REPOSITORIES = (
    paper_inventory,
    analytics,
    attempts,
    evaluations,
    users,
    sessions,
    consents,
    deletion_ledger,
    resources,
    resource_chunks,
    question_versions,
    audit_events,
    bookmarks,
    recommendation_snapshots,
)


def _fresh(db) -> None:
    for name in indexes.collection_names():
        db.drop_collection(name)


def test_ensure_all_creates_every_index_and_is_repeatable(db) -> None:
    _fresh(db)
    first = indexes.ensure_all(db)
    second = indexes.ensure_all(db)  # nothing changes, nothing fails
    assert first == second == len(indexes.INDEXES)
    for spec in indexes.INDEXES:
        if spec.keys[0][1] == "text":  # MongoDB stores a text index under internal key names
            expected = [("_fts", "text"), ("_ftsx", 1)]
        else:
            expected = list(spec.keys)
        stored = [
            [tuple(pair) for pair in info["key"]]
            for info in db[spec.collection].index_information().values()
        ]
        assert expected in stored, f"{spec.collection} {spec.keys} missing"


def test_unique_and_partial_options_are_applied(db) -> None:
    _fresh(db)
    indexes.ensure_all(db)
    info = db.attempts.index_information()
    partial = [i for i in info.values() if i.get("partialFilterExpression")]
    assert partial[0]["unique"] is True
    assert partial[0]["partialFilterExpression"] == {"active": True}
    ttl = [i for i in db.audit_events.index_information().values() if "expireAfterSeconds" in i]
    assert ttl[0]["expireAfterSeconds"] == audit_events.RETENTION_SECONDS


def test_repository_indexes_match_the_central_list(db) -> None:
    """Both orders run without an IndexOptionsConflict, so neither list can drift."""
    _fresh(db)
    for repository in REPOSITORIES:
        repository.ensure_indexes.cache_clear()
        repository.ensure_indexes()
    indexes.ensure_all(db)
    for repository in REPOSITORIES:
        repository.ensure_indexes.cache_clear()
        repository.ensure_indexes()


def test_ensure_all_uses_nothing_newer_than_mongodb_6(db) -> None:
    """No wildcard indexes; partial filters use plain equality only."""
    for spec in indexes.INDEXES:
        assert all(direction != "$**" for _, direction in spec.keys)
        assert not any(name.startswith("wildcard") for name in spec.options)
        expression = spec.options.get("partialFilterExpression", {})
        assert all(not isinstance(v, dict) for v in expression.values())
