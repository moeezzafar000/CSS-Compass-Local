"""Decide what an import would write, then write it so that a failure leaves no partial result.

`make_plan` only reads. The dry run prints its answer and stops; the real run writes exactly
that plan, so the two cannot disagree. `apply_plan` records what it changes and puts every
collection back if any write fails (the native MongoDB is a single server, so there are no
transactions to lean on). A crash of the whole process cannot be undone, but the import is
safe to run again: stable ids and the same plan finish the job.

Rules for a record that already exists (same stable `_id`):
- same content: left alone ("unchanged"). Review state is never touched, except that a
  placeholder run with --publish publishes a still-untouched draft;
- different content, and the stored copy is an untouched draft (revision 1): updated;
- different content, and the stored copy was approved, withdrawn, rejected or edited in the
  app: a CONFLICT. Nothing is written. Change it in the admin screens (a new version) or
  change the key in the file;
- subjects, topics and sources have no admin screen, so the files are their only source:
  a changed file updates them. Existing accounts are never touched (no password reset).
"""

from dataclasses import dataclass, field
from typing import Any

import bson
from pymongo import ReplaceOne
from pymongo.database import Database

CONTENT = ("rubric_versions", "resources", "question_versions")
# Written in this order, so a half-finished run never has content without its references.
ORDER = ("users", "subjects", "topics", "sources", *CONTENT)
_LIFECYCLE = frozenset(
    {
        "status",
        "revision",
        "reviewer_id",
        "published_at",
        "approved_by",
        "approved_at",
        "updated_at",
        "created_at",
        "available_content_count",
    }
)
_UNIQUE = {
    "users": ("email_normalized",),
    "subjects": ("code", "syllabus_version"),
    "topics": ("subject_id", "code", "syllabus_version"),
}
_SEEDED = ("subjects", "topics", *CONTENT)  # these carry `seed_set`


class ImportFailedError(RuntimeError):
    """A write failed. `rolled_back` says whether the database is back as it was."""

    def __init__(self, message: str, rolled_back: bool) -> None:
        super().__init__(message)
        self.rolled_back = rolled_back


@dataclass
class CollectionPlan:
    new: list[dict[str, Any]] = field(default_factory=list)
    updated: list[tuple[dict[str, Any], dict[str, Any]]] = field(default_factory=list)  # (new, old)
    unchanged: int = 0
    orphans: int = 0  # stored from an earlier import, not in these files; left in place

    def row(self) -> dict[str, int]:
        return {
            "new": len(self.new),
            "updated": len(self.updated),
            "unchanged": self.unchanged,
            "not_in_files": self.orphans,
        }


@dataclass
class ImportPlan:
    collections: dict[str, CollectionPlan] = field(default_factory=dict)
    conflicts: list[str] = field(default_factory=list)

    def rows(self) -> dict[str, dict[str, int]]:
        return {name: self.collections[name].row() for name in ORDER if name in self.collections}

    def writes(self) -> int:
        return sum(len(p.new) + len(p.updated) for p in self.collections.values())


def _plain(document: dict[str, Any]) -> dict[str, Any]:
    """A document as MongoDB would hand it back (datetimes come back without a zone)."""
    return bson.decode(bson.encode(document))


def _content(document: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in _plain(document).items() if k not in _LIFECYCLE}


def _is_untouched_draft(stored: dict[str, Any]) -> bool:
    return stored.get("status") == "DRAFT" and stored.get("revision") == 1


def _classify(
    collection: str, document: dict[str, Any], stored: dict[str, Any] | None, publish: bool
) -> str:
    if stored is None:
        return "new"
    if collection == "users":
        return "unchanged"
    if _content(document) == _content(stored):
        wants_publish = publish and document.get("status") == "PUBLISHED"
        if collection in CONTENT and wants_publish and _is_untouched_draft(stored):
            return "updated"
        return "unchanged"
    if collection in CONTENT and not _is_untouched_draft(stored):
        return "conflict"
    return "updated"


def _label(collection: str, document: dict[str, Any]) -> str:
    name = document.get("code") or document.get("title") or document.get("prompt") or ""
    return f"{collection} {document['_id']} ({str(name)[:50]})"


def _unique_conflicts(db: Database, collection: str, document: dict[str, Any]) -> list[str]:
    fields = _UNIQUE.get(collection)
    if not fields:
        return []
    query = {f: document[f] for f in fields}
    other = db[collection].find_one({**query, "_id": {"$ne": document["_id"]}}, {"_id": 1})
    if other is None:
        return []
    detail = ", ".join(f"{f} {document[f]}" for f in fields)
    return [f"{_label(collection, document)} clashes with another stored record ({detail})"]


def make_plan(
    db: Database,
    documents: dict[str, list[dict[str, Any]]],
    seed_set: str,
    *,
    publish: bool,
    empty: bool = False,
    mixed: bool = False,
) -> ImportPlan:
    """Read-only. `empty` plans against an empty database (a reset is about to happen).
    `mixed` allows another content set to be there already; only the demo loader
    (scripts.load_content, _demo and _test databases) may pass it."""
    plan = ImportPlan()
    for collection in ORDER:
        wanted = documents.get(collection, [])
        part = plan.collections.setdefault(collection, CollectionPlan())
        stored: dict[Any, dict[str, Any]] = {}
        if not empty and wanted:
            ids = [d["_id"] for d in wanted]
            stored = {row["_id"]: row for row in db[collection].find({"_id": {"$in": ids}})}
        for document in wanted:
            outcome = _classify(collection, document, stored.get(document["_id"]), publish)
            if outcome == "new":
                part.new.append(document)
            elif outcome == "updated":
                part.updated.append((document, stored[document["_id"]]))
            elif outcome == "conflict":
                label = _label(collection, document)
                plan.conflicts.append(
                    f"{label} is already {stored[document['_id']].get('status')} "
                    f"(revision {stored[document['_id']].get('revision')}) and the file differs; "
                    "it will not be overwritten"
                )
            else:
                part.unchanged += 1
            if outcome in ("new", "updated") and not empty:
                plan.conflicts.extend(_unique_conflicts(db, collection, document))
        if empty:
            continue
        if collection in _SEEDED:
            other_set = {"seed_set": {"$exists": True, "$ne": seed_set}}
            clash = None if mixed else db[collection].find_one(other_set)
            if clash is not None:
                plan.conflicts.append(
                    f"{collection} already holds '{clash['seed_set']}' content; this import is "
                    f"'{seed_set}'. Use a fresh database so the two never mix"
                )
            ids = [d["_id"] for d in wanted]
            part.orphans = db[collection].count_documents(
                {"seed_set": seed_set, "_id": {"$nin": ids}}
            )
    return plan


def _operations(collection: str, plan: CollectionPlan, password_hash: str) -> list[ReplaceOne]:
    documents = [*plan.new, *(new for new, _ in plan.updated)]
    if collection == "users":
        documents = [{**d, "password_hash": password_hash} for d in documents]
    return [ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in documents]


def _roll_back(db: Database, journal: list[tuple[str, list[Any], list[dict[str, Any]]]]) -> None:
    for collection, new_ids, old_documents in reversed(journal):
        if new_ids:
            db[collection].delete_many({"_id": {"$in": new_ids}})
        if old_documents:
            db[collection].bulk_write(
                [ReplaceOne({"_id": d["_id"]}, d, upsert=True) for d in old_documents],
                ordered=False,
            )


def apply_plan(db: Database, plan: ImportPlan, password_hash: str, after: Any = None) -> None:
    """Write the plan. If anything fails, put every touched collection back and say so.

    `after` runs once all writes have succeeded (and again after a rollback), to refresh the
    counts derived from the content.
    """
    journal: list[tuple[str, list[Any], list[dict[str, Any]]]] = []
    try:
        for collection in ORDER:
            part = plan.collections.get(collection)
            if part is None or not (part.new or part.updated):
                continue
            # Noted before the write: a bulk that stops half way is covered too.
            journal.append(
                (collection, [d["_id"] for d in part.new], [old for _, old in part.updated])
            )
            db[collection].bulk_write(_operations(collection, part, password_hash), ordered=False)
        if after is not None:
            after(db)
    except Exception as exc:
        try:
            _roll_back(db, journal)
            if after is not None:
                after(db)
        except Exception as rollback_error:
            raise ImportFailedError(
                f"The import failed ({exc}) and the undo failed too ({rollback_error}). "
                "Run the same import again: it is safe to repeat and will finish the job.",
                rolled_back=False,
            ) from exc
        raise ImportFailedError(
            f"The import failed and nothing was kept: {exc}", rolled_back=True
        ) from exc
