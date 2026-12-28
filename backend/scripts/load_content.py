"""Load content batches into a DEMO database, on top of the placeholder demo data.

Run in backend/ after scripts.demo_reset (backend/scripts/demo.sh does both):

    uv run python -m scripts.load_content --dry-run     # check and report; change nothing
    uv run python -m scripts.load_content               # load every batch

Batches are folders under backend/storage/content-batches (ignored by Git; --batches for another
place), read by scripts.content_batch. Each item arrives as a DRAFT. A batch with approval.json
is then submitted and approved through the same review service as the admin screens, and the
approval statement is written to the audit record of every item. Without that file the items
stay drafts for a reviewer.

Once approved content is in, the placeholder items it replaces are withdrawn (restorable):
everything labelled [Placeholder], placeholder MCQs in subjects that now have real ones, and
placeholder past-paper questions in subjects that now have real ones.

Only a local database whose name ends in _demo or _test, with no real account in it. Safe to run
again: unchanged items are left alone.
"""

import argparse
import re
import sys
from pathlib import Path
from typing import Any

from bson import ObjectId
from pymongo.database import Database

from app.config import get_settings
from app.db import get_db, indexes
from app.schemas.content import ContentType, ReviewDecision, ReviewRequest
from app.services import content_workflow
from scripts import seed
from scripts.content_batch import Batch, read_batches
from scripts.seed_build import REPO_ROOT, FixtureError
from scripts.seed_plan import ImportFailedError, ImportPlan, apply_plan, make_plan

DEFAULT_BATCHES = REPO_ROOT / "backend" / "storage" / "content-batches"
# Rubrics first: a question points at its rubric.
_REVIEWED = {
    "rubric_versions": ContentType.RUBRIC,
    "resources": ContentType.RESOURCE,
    "question_versions": ContentType.QUESTION,
}


def _reviewer(db: Database) -> ObjectId:
    """The demo reviewer account. Refuses anything but a demo database with demo accounts."""
    if not seed.is_disposable(db.name):
        raise seed.ImportRefusedError(
            f"'{db.name}' is not a demo database: its name must end in _demo or _test."
        )
    if db.users.find_one({"email_normalized": {"$not": re.compile(r"@example\.test$")}}):
        raise seed.ImportRefusedError(
            f"'{db.name}' holds an account that is not a demo account (@example.test)."
        )
    reviewer = db.users.find_one(
        {"role": "ADMIN", "reviewer_capability": True, "status": "ACTIVE"}, {"_id": 1}
    )
    if reviewer is None:
        raise seed.ImportRefusedError(
            f"'{db.name}' has no demo reviewer account. Run scripts.demo_reset first."
        )
    return reviewer["_id"]


def _merged(batches: list[Batch]) -> dict[str, list[dict[str, Any]]]:
    documents: dict[str, list[dict[str, Any]]] = {}
    for batch in batches:
        for collection, found in batch.documents.items():
            documents.setdefault(collection, []).extend(found)
    return documents


def _review(
    content_type: ContentType,
    document: dict[str, Any],
    decision: ReviewDecision,
    reason: str,
    actor: ObjectId,
) -> None:
    request = ReviewRequest(
        decision=decision, expected_revision=document["revision"], reason=reason[:500]
    )
    saved = content_workflow.review(content_type, str(document["_id"]), request, actor)
    document.update(status=saved.status, revision=saved.revision)


def _publish(db: Database, batches: list[Batch], actor: ObjectId) -> int:
    """Submit and approve what is still a draft in every approved batch."""
    published = 0
    for collection, content_type in _REVIEWED.items():
        for batch in batches:
            if batch.approval is None:
                continue
            ids = [d["_id"] for d in batch.documents.get(collection, [])]
            waiting = {"_id": {"$in": ids}, "status": {"$in": ["DRAFT", "PENDING_REVIEW"]}}
            for document in list(db[collection].find(waiting)):
                if document["status"] == "DRAFT":
                    _review(content_type, document, ReviewDecision.SUBMIT, batch.approval, actor)
                _review(content_type, document, ReviewDecision.APPROVE, batch.approval, actor)
                published += 1
    return published


def _replaced(db: Database, batches: list[Batch]) -> dict[str, list[dict[str, Any]]]:
    """The published placeholder items that approved batches replace."""
    approved = _merged([b for b in batches if b.approval is not None])
    if not any(approved.get(name) for name in _REVIEWED):
        return {}
    questions = approved.get("question_versions", [])
    with_mcqs = sorted({q["subject_id"] for q in questions if q["type"] == "MCQ"})
    with_papers = sorted({q["subject_id"] for q in questions if "past_paper" in q})
    label = re.compile(r"\[Placeholder\]")
    live = {"seed_set": "placeholder", "status": "PUBLISHED"}
    return {
        "resources": list(db.resources.find({**live, "title": label})),
        "question_versions": list(
            db.question_versions.find(
                {
                    **live,
                    "$or": [
                        {"prompt": label},
                        {"type": "MCQ", "subject_id": {"$in": with_mcqs}},
                        {"past_paper": {"$exists": True}, "subject_id": {"$in": with_papers}},
                    ],
                }
            )
        ),
    }


def _retire(replaced: dict[str, list[dict[str, Any]]], actor: ObjectId) -> int:
    reason = "Demo: placeholder sample replaced by approved content."
    for collection, documents in replaced.items():
        for document in documents:
            _review(_REVIEWED[collection], document, ReviewDecision.WITHDRAW, reason, actor)
    return sum(len(documents) for documents in replaced.values())


def _print_plan(db: Database, batches: list[Batch], plan: ImportPlan) -> None:
    print(f"Database '{db.name}'.")
    for batch in batches:
        counts = ", ".join(f"{len(docs)} {name}" for name, docs in batch.documents.items() if docs)
        state = "approved" if batch.approval else "no approval.json, stays DRAFT"
        print(f"  batch {batch.name} ({state}): {counts}")
    for name, row in plan.rows().items():
        if row["new"] or row["updated"] or row["unchanged"]:
            print(
                f"  {name:<18}new {row['new']}, updated {row['updated']}, "
                f"unchanged {row['unchanged']}"
            )


def concept_links(db: Database) -> tuple[int, int, list[str]]:
    """Published concept rubrics: points with a study link, how many of those reach at least one
    PUBLISHED resource, and each link that reaches nothing published (a missing or withdrawn
    note, or a mistyped key in data/fixtures/rubrics.json)."""
    rubrics = list(db.rubric_versions.find({"status": "PUBLISHED"}, {"title": 1, "concepts": 1}))
    wanted = {
        r
        for rubric in rubrics
        for c in rubric.get("concepts") or []
        for r in c.get("resource_ids") or []
    }
    live = {
        d["_id"]
        for d in db.resources.find(
            {"_id": {"$in": list(wanted)}, "status": "PUBLISHED"}, {"_id": 1}
        )
    }
    linked = reached = 0
    dangling: list[str] = []
    for rubric in rubrics:
        for concept in rubric.get("concepts") or []:
            ids = concept.get("resource_ids") or []
            if not ids:
                continue
            linked += 1
            reached += any(r in live for r in ids)
            dangling += [
                f"{rubric.get('title')} {concept['id']} -> {r}" for r in ids if r not in live
            ]
    return linked, reached, dangling


def _print_concept_links(db: Database) -> None:
    linked, reached, dangling = concept_links(db)
    print(f"Concept links: {reached} of {linked} linked points reach a published note.")
    for line in dangling:
        print(f"  not published (placeholder withdrawn, or missing): {line}")


def load(db: Database, root: Path, *, dry_run: bool = False) -> None:
    """Raises FixtureError or ImportRefusedError before anything is written."""
    batches = read_batches(root)
    if not batches:
        print(f"No content batches in {root}; nothing to load.")
        return
    actor = _reviewer(db)
    plan = make_plan(db, _merged(batches), "real", publish=False, mixed=True)
    _print_plan(db, batches, plan)
    if plan.conflicts:
        raise seed.ImportRefusedError(
            f"{len(plan.conflicts)} record(s) cannot be loaded; nothing was written",
            plan.conflicts,
        )
    if dry_run:
        print("DRY RUN, nothing was written.")
        return
    indexes.ensure_all(db)
    apply_plan(db, plan, "", after=seed._refresh_content_counts)
    published = _publish(db, batches, actor)
    retired = _retire(_replaced(db, batches), actor)
    seed._refresh_content_counts(db)
    print(f"Loaded. Approved and published {published}; withdrew {retired} placeholder item(s).")
    _print_concept_links(db)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Load content batches into a demo database.")
    parser.add_argument("--dry-run", action="store_true", help="check and report; write nothing")
    parser.add_argument("--batches", type=Path, default=DEFAULT_BATCHES, help="batch folders")
    args = parser.parse_args(argv)
    seed.require_local(get_settings().mongodb_uri)
    try:
        load(get_db(), args.batches, dry_run=args.dry_run)
    except (FixtureError, seed.ImportRefusedError) as exc:
        print(f"Load stopped: {exc}", file=sys.stderr)
        for problem in exc.problems:
            if problem != str(exc):
                print(f"  - {problem}", file=sys.stderr)
        return 1
    except ImportFailedError as exc:
        print(f"Load failed: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
