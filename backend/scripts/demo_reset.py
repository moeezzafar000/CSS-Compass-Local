"""Put a demo environment back to a clean, known state: the placeholder content, published.

Run in backend/ with the DEMO settings in the environment (see docs/runbooks/demo-setup.md):

    uv run python -m scripts.demo_reset --dry-run
    uv run python -m scripts.demo_reset --confirm-reset css_compass_demo

It does what `scripts.seed --reset` does (the A1.8 guards are used as they are: a database whose
name ends in _demo or _test, its name typed in full, no real accounts in it) and also clears what
a demo leaves outside MongoDB: its uploaded PDFs and its deletion ledger copy. Without that, a
demo student who deleted their account would be purged again after every reset, because the seed
gives the same demo account the same id each time.

Because it deletes files and a ledger, it also refuses to run unless FILE_STORAGE_DIR and
DELETION_LEDGER_COPY point somewhere other than the defaults, which are the real ones. Stop the
API and the worker first.
"""

import argparse
import re
import sys
from pathlib import Path

from app.config import Settings, get_settings
from app.db import get_db
from scripts import seed
from scripts.seed_build import FixtureError
from scripts.seed_plan import ImportFailedError

_PDF = re.compile(r"[0-9a-f]{32}\.pdf")


def require_separate_storage(file_dir: Path, ledger: Path) -> None:
    """The demo must not share the real private files or the real deletion ledger."""
    for name, value in (("FILE_STORAGE_DIR", file_dir), ("DELETION_LEDGER_COPY", ledger)):
        default = Settings.model_fields[name.lower()].default
        if Path(value).resolve() == Path(default).resolve():
            raise seed.ImportRefusedError(
                f"{name} is the default location, which is where the real data lives. A demo "
                f"reset clears it, so set {name} to a demo-only path (docs/runbooks/demo-setup.md)."
            )


def clear_outside_database(file_dir: Path, ledger: Path) -> tuple[int, bool]:
    """Delete the demo's stored PDFs (only files the app itself names) and its ledger copy."""
    removed = 0
    if file_dir.is_dir():
        for entry in file_dir.iterdir():
            if entry.is_file() and (_PDF.fullmatch(entry.name) or entry.suffix == ".part"):
                entry.unlink()
                removed += 1
    had_ledger = ledger.is_file()
    if had_ledger:
        ledger.unlink()
    return removed, had_ledger


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Reset the demo database, files and ledger.")
    parser.add_argument("--dry-run", action="store_true", help="check and report; change nothing")
    parser.add_argument("--confirm-reset", metavar="NAME", help="the demo database name")
    parser.add_argument("--fixtures", type=Path, help="folder with the fixture JSON files")
    parser.add_argument("--manifest", type=Path, help="path to the sources CSV")
    args = parser.parse_args(argv)

    settings = get_settings()
    seed.require_local(settings.mongodb_uri)
    db = get_db()
    options = {"fixtures": args.fixtures, "manifest": args.manifest, "publish": True}
    try:
        require_separate_storage(settings.file_storage_dir, settings.deletion_ledger_copy)
        # The same checks and the same plan as the real run, with nothing written or deleted.
        report = seed.seed(
            db, reset=True, dry_run=True, confirm_reset=args.confirm_reset, **options
        )
        if args.dry_run:
            seed._print(report)
            print(
                f"Would also clear the PDFs in {settings.file_storage_dir} "
                f"and the ledger copy {settings.deletion_ledger_copy}."
            )
            return 1 if report.conflicts else 0
        removed, had_ledger = clear_outside_database(
            settings.file_storage_dir, settings.deletion_ledger_copy
        )
        report = seed.seed(db, reset=True, confirm_reset=args.confirm_reset, **options)
    except (FixtureError, seed.ImportRefusedError) as exc:
        print(f"Demo reset stopped: {exc}", file=sys.stderr)
        for problem in exc.problems:
            if problem != str(exc):
                print(f"  - {problem}", file=sys.stderr)
        return 1
    except ImportFailedError as exc:
        print(f"Demo reset failed: {exc}", file=sys.stderr)
        return 2
    seed._print(report)
    print(f"\nCleared {removed} stored PDF(s) and {'the' if had_ledger else 'no'} ledger copy.")
    print("Start the API and the worker, then sign in with the demo logins above.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
