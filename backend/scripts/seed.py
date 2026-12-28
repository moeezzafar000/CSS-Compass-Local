"""Import content into the local database: demo data, or reviewed content files.

Run in backend/:

    uv run python -m scripts.seed --dry-run         # check the files and say what would change
    uv run python -m scripts.seed                   # import; everything arrives as a DRAFT
    uv run python -m scripts.seed --publish         # placeholder demo data only: publish it
    uv run python -m scripts.seed --reset --confirm-reset NAME   # demo databases only

Data comes from data/fixtures/*.json and data/manifests/sources.csv (or --fixtures and
--manifest). Every document carries a `seed_set` field naming its content set.

Safe by design:
- it refuses any MongoDB that is not on this machine and accounts that do not end in
  @example.test;
- everything is checked before the first write, and a failing write is undone;
- imported content is a DRAFT. Students only see PUBLISHED content (SRS 3.4), so a person
  submits and approves each item in the admin screens. `--publish` exists for the placeholder
  demo data and is refused for real content;
- a record that was approved or edited in the app is never overwritten: the import stops and
  lists it. Running the same import again changes nothing;
- `--reset` drops the whole database, so it works only on a database whose name ends in
  `_demo` or `_test`, only when you repeat that name with `--confirm-reset`, and never when
  real accounts exist in it.
"""

import argparse
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

from pymongo.database import Database
from pymongo.uri_parser import parse_uri

from app.config import get_settings
from app.db import get_client, get_db, indexes
from app.services import passwords
from scripts.seed_build import FixtureError, SeedData, build
from scripts.seed_plan import ImportFailedError, ImportPlan, apply_plan, make_plan

LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}
DEMO_PASSWORD = os.environ.get("SEED_PASSWORD", "Passw0rd-Seed-Only")
DISPOSABLE = re.compile(r"_(demo|test)$")


class ImportRefusedError(Exception):
    """The import was stopped before anything was written. `problems` says why."""

    def __init__(self, message: str, problems: list[str] | None = None) -> None:
        super().__init__(message)
        self.problems = problems if problems is not None else [message]


@dataclass
class Report:
    """What the import did, or with `dry_run` what it would do. The same plan feeds both."""

    database: str
    dry_run: bool
    reset: bool
    publish: bool
    seed_set: str
    rows: dict[str, dict[str, int]]
    conflicts: list[str]
    warnings: list[str]
    data: SeedData
    plan: ImportPlan = field(repr=False)

    @property
    def writes(self) -> int:
        return self.plan.writes()


def require_local(uri: str) -> None:
    hosts = {host for host, _ in parse_uri(uri)["nodelist"]}
    if not hosts or not hosts <= LOCAL_HOSTS:
        raise SystemExit(
            f"Refusing: the seed only runs against a local MongoDB, not {sorted(hosts)}."
        )


def is_disposable(name: str) -> bool:
    """A database that is meant to be thrown away: its name ends in _demo or _test."""
    return DISPOSABLE.search(name) is not None


def _require_reset_allowed(db: Database, confirm: str | None) -> None:
    if not is_disposable(db.name):
        raise ImportRefusedError(
            f"--reset drops the whole database. '{db.name}' is not marked as disposable: only "
            "a database whose name ends in _demo or _test can be reset. Point MONGODB_URI at "
            "one, for example mongodb://localhost:27017/css_compass_demo"
        )
    if confirm != db.name:
        raise ImportRefusedError(
            f"--reset needs --confirm-reset {db.name} (the database name, typed in full)."
        )
    real = db.users.find_one({"email_normalized": {"$not": re.compile(r"@example\.test$")}})
    if real is not None:
        raise ImportRefusedError(
            f"Refusing to reset '{db.name}': it holds an account that is not a demo account "
            "(@example.test). Nothing was dropped."
        )


def _refresh_content_counts(db: Database) -> None:
    """subjects/topics.available_content_count: published resources plus questions."""
    for field_name, target in (("subject_id", "subjects"), ("topic_ids", "topics")):
        totals: dict[object, int] = {}
        for collection in ("resources", "question_versions"):
            pipeline: list[dict[str, object]] = [{"$match": {"status": "PUBLISHED"}}]
            if field_name == "topic_ids":
                pipeline.append({"$unwind": "$topic_ids"})
            pipeline.append({"$group": {"_id": f"${field_name}", "n": {"$sum": 1}}})
            for row in db[collection].aggregate(pipeline):
                totals[row["_id"]] = totals.get(row["_id"], 0) + row["n"]
        for item_id, total in totals.items():
            db[target].update_one({"_id": item_id}, {"$set": {"available_content_count": total}})


def seed(
    db: Database,
    *,
    reset: bool = False,
    fixtures: Path | None = None,
    manifest: Path | None = None,
    publish: bool = False,
    dry_run: bool = False,
    confirm_reset: str | None = None,
) -> Report:
    """Check, plan and (unless `dry_run`) write.

    Raises FixtureError for a wrong file and ImportRefusedError for a guard or a conflict, both
    before anything is written, and ImportFailedError if a write fails (and was undone).
    """
    data = build(fixtures, manifest, publish=publish)
    seed_set = next(iter(data.sets))
    if publish and seed_set != "placeholder":
        raise ImportRefusedError(
            "--publish is only for the placeholder demo data. Real content is imported as "
            "DRAFT and published by a reviewer in the admin screens (SRS 3.4)."
        )
    if reset:
        _require_reset_allowed(db, confirm_reset)
    plan = make_plan(db, data.documents, seed_set, publish=publish, empty=reset)
    report = Report(
        database=db.name,
        dry_run=dry_run,
        reset=reset,
        publish=publish,
        seed_set=seed_set,
        rows=plan.rows(),
        conflicts=plan.conflicts,
        warnings=data.warnings,
        data=data,
        plan=plan,
    )
    if dry_run:
        return report
    if plan.conflicts:
        raise ImportRefusedError(
            f"{len(plan.conflicts)} record(s) cannot be imported; nothing was written",
            plan.conflicts,
        )
    if reset:
        get_client().drop_database(db.name)
    indexes.ensure_all(db)
    pwhash = passwords.hash_password(DEMO_PASSWORD) if plan.collections["users"].new else ""
    apply_plan(db, plan, pwhash, after=_refresh_content_counts)
    return report


def _print(report: Report) -> None:
    mode = "DRY RUN, nothing was written" if report.dry_run else "Import finished"
    state = "PUBLISHED (placeholder demo)" if report.publish else "DRAFT, to be reviewed"
    print(f"{mode}. Database '{report.database}', content set '{report.seed_set}', as {state}.")
    if report.reset:
        action = "would be dropped first" if report.dry_run else "was dropped first"
        print(f"The whole database {action} (--reset).")
    print(f"  {'collection':<18}{'new':>6}{'updated':>9}{'unchanged':>11}{'not in files':>14}")
    for name, row in report.rows.items():
        print(
            f"  {name:<18}{row['new']:>6}{row['updated']:>9}{row['unchanged']:>11}"
            f"{row['not_in_files']:>14}"
        )
    for line in report.warnings:
        print(f"warning: {line}")
    if any(row["not_in_files"] for row in report.rows.values()):
        print("'not in files' records come from an earlier import and are left in place.")
    if report.seed_set == "placeholder":
        print("WARNING: this is PLACEHOLDER content (see seed_set). Replace it before a pilot.")
    if not report.publish and not report.dry_run and report.writes:
        print("Nothing is visible to students until each item is approved in the admin screens.")
    if report.seed_set == "placeholder" and report.plan.collections["users"].new:
        print(f"\nDemo logins (made up; password for all: {DEMO_PASSWORD}):")
        for user in report.plan.collections["users"].new:
            print(f"  {user['email_normalized']:<26}{user['role']}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Import content into the local database.")
    parser.add_argument("--dry-run", action="store_true", help="check and report; write nothing")
    parser.add_argument("--publish", action="store_true", help="publish placeholder demo data")
    parser.add_argument("--reset", action="store_true", help="drop a _demo or _test database first")
    parser.add_argument("--confirm-reset", metavar="NAME", help="the database name, for --reset")
    parser.add_argument("--fixtures", type=Path, help="folder with the fixture JSON files")
    parser.add_argument("--manifest", type=Path, help="path to the sources CSV")
    args = parser.parse_args(argv)

    uri = get_settings().mongodb_uri
    require_local(uri)
    db = get_db()
    try:
        report = seed(
            db,
            reset=args.reset,
            fixtures=args.fixtures,
            manifest=args.manifest,
            publish=args.publish,
            dry_run=args.dry_run,
            confirm_reset=args.confirm_reset,
        )
    except (FixtureError, ImportRefusedError) as exc:
        print(f"Import stopped: {exc}", file=sys.stderr)
        for problem in exc.problems:
            if problem != str(exc):
                print(f"  - {problem}", file=sys.stderr)
        return 1
    except ImportFailedError as exc:
        print(f"Import failed: {exc}", file=sys.stderr)
        return 2
    _print(report)
    if report.conflicts:
        print(f"\n{len(report.conflicts)} record(s) would be refused:", file=sys.stderr)
        for line in report.conflicts:
            print(f"  - {line}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
