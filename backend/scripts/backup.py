"""Back up and restore the database, the private files and the deletion ledger (NFR-09, BR-13).

Run in backend/ (the same on macOS and Windows):

    uv run python -m scripts.backup create              # back up, then rotate (30 days)
    uv run python -m scripts.backup status              # newest backup and its age (exit 1 > 24 h)
    uv run python -m scripts.backup list
    uv run python -m scripts.backup verify latest       # checksums and tar, no database needed
    uv run python -m scripts.backup rotate --dry-run
    uv run python -m scripts.backup ledger-sync FILE    # add the ledger's lines to an off-host copy
    uv run python -m scripts.backup restore latest --confirm-target NAME

Settings come from .env or the environment: MONGODB_URI (the database to back up, or to restore
INTO), FILE_STORAGE_DIR, DELETION_LEDGER_COPY and BACKUP_DIR. Restore goes into a clean target
only (an empty database, an empty file folder), never uses --drop, and runs the deletion replay
before it reports the data ready. Nothing here schedules itself: see
docs/runbooks/backup-restore.md.
"""

import argparse
import json
import platform
import shutil
import subprocess
import sys
import time
from datetime import timedelta
from pathlib import Path

from pymongo.errors import PyMongoError

from app.config import get_settings
from app.db import get_client, get_db
from app.repositories.deletion_ledger_copy import LedgerCopyDamagedError
from app.services import account_deletion_service
from app.services.startup import prepare_database
from scripts import backup_files as files
from scripts import backup_mongo as mongo
from scripts.backup_files import BackupError, BackupInfo

REPO_ROOT = Path(__file__).resolve().parents[2]
RECOVERY_POINT = timedelta(hours=24)  # NFR-09: at most 24 hours of work can be lost
RESTORE_LIMIT_SECONDS = 4 * 3600  # NFR-09: restore rehearsal within 4 hours


def _git_ignores(path: Path) -> bool | None:
    try:
        result = subprocess.run(
            ["git", "check-ignore", "-q", str(path / "x")],
            cwd=REPO_ROOT,
            capture_output=True,
            timeout=30,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    return {0: True, 1: False}.get(result.returncode)


def _backup_dir() -> Path:
    directory = get_settings().backup_dir
    files.ensure_outside_git(directory, REPO_ROOT, _git_ignores(directory))
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    files.restrict(directory)
    return directory


def _timed(timings: dict[str, float], step: str, started: float) -> None:
    timings[step] = round(time.perf_counter() - started, 3)


# ---- create ------------------------------------------------------------------------------------


def create_backup() -> BackupInfo:
    """Database first, then the files, then the ledger. Files after the database so every file
    the dumped records point to exists; the ledger last so it knows every deletion the dumped
    database might still hold. A failed run leaves nothing behind and rotates nothing."""
    settings = get_settings()
    mongo.require_local(settings.mongodb_uri)
    directory = _backup_dir()
    now = files.utc_now()
    final = directory / files.backup_name(now)
    if final.exists():
        raise BackupError(f"{final.name} already exists: wait a second and run it again.")
    work = directory / f"{files.TEMP_PREFIX}{final.name}"
    work.mkdir(mode=0o700)
    timings: dict[str, float] = {}
    start = time.perf_counter()
    try:
        db = get_db()
        server_version = get_client().server_info()["version"]
        step = time.perf_counter()
        counts = mongo.dump_database(settings.mongodb_uri, db.name, str(work / files.DATABASE_FILE))
        if not counts and set(db.list_collection_names()) - set(mongo.EXCLUDED):
            raise BackupError("mongodump gave no document counts; the dump cannot be trusted.")
        files.restrict(work / files.DATABASE_FILE)
        _timed(timings, "database", step)
        step = time.perf_counter()
        stored = files.pack_files(settings.file_storage_dir, work / files.FILES_FILE)
        _timed(timings, "files", step)
        step = time.perf_counter()
        ledger = work / files.LEDGER_FILE
        files.merge_ledgers([settings.deletion_ledger_copy], ledger)
        _timed(timings, "ledger", step)
        timings["total"] = round(time.perf_counter() - start, 3)
        manifest = {
            "format": files.FORMAT,
            "id": final.name,
            "created_at": now.isoformat(),
            "expires_at": (now + files.RETENTION).isoformat(),
            "database": db.name,
            "server_version": server_version,
            "tools": {
                "mongodump": mongo.tool_version(mongo.find_tool("mongodump")),
                "mongorestore": mongo.tool_version(mongo.find_tool("mongorestore")),
                "python": platform.python_version(),
            },
            "excluded_collections": list(mongo.EXCLUDED),
            "collections": counts,
            "files": stored,
            "ledger_lines": files.count_lines(ledger),
            "artifacts": {name: files.describe(work / name) for name in files.ARTIFACTS},
            "timings_seconds": timings,
        }
        files.write_manifest(work, manifest)
        files.verify_backup(work)
        work.rename(final)
    except BaseException:
        shutil.rmtree(work, ignore_errors=True)
        raise
    return BackupInfo(final, manifest)


def _print_created(info: BackupInfo, removed: list[str]) -> None:
    manifest = info.manifest
    size = sum(item["bytes"] for item in manifest["artifacts"].values())
    docs = sum(manifest["collections"].values())
    print(f"Backup {info.path.name} written to {info.path.parent}")
    print(
        f"  database '{manifest['database']}': {docs} documents in "
        f"{len(manifest['collections'])} collections (sessions are not backed up)"
    )
    print(
        f"  private files: {manifest['files']['count']}; ledger lines: {manifest['ledger_lines']}"
    )
    print(
        f"  {size / 1e6:.2f} MB, {manifest['timings_seconds']['total']} s; "
        f"kept until {manifest['expires_at'][:10]}"
    )
    if removed:
        print(f"  rotated away (older than 30 days): {', '.join(removed)}")


# ---- restore -----------------------------------------------------------------------------------


def restore_backup(
    which: str, confirm_target: str, extra_ledgers: list[Path], report: Path | None
) -> dict:
    """Restore into the database MONGODB_URI names, the folder FILE_STORAGE_DIR names and the
    ledger DELETION_LEDGER_COPY names, all of which must be clean, then replay the deletions."""
    settings = get_settings()
    mongo.require_local(settings.mongodb_uri)
    folder = files.resolve_backup(_backup_dir(), which)
    start = time.perf_counter()
    timings: dict[str, float] = {}
    step = time.perf_counter()
    manifest = files.verify_backup(folder)
    _timed(timings, "verify", step)

    target = get_db()
    if confirm_target != target.name:
        raise BackupError(
            f"--confirm-target must be the name of the database being restored into, "
            f"'{target.name}' (typed in full)."
        )
    if target.list_collection_names():
        raise BackupError(
            f"Database '{target.name}' is not empty. Restore goes into a clean target only; "
            "point MONGODB_URI at a new database name or drop the failed attempt yourself."
        )
    files.require_empty_folder(settings.file_storage_dir, "private file folder")

    print(f"Restoring {folder.name} (taken {manifest['created_at'][:19]}Z) into '{target.name}'")
    step = time.perf_counter()
    mongo.restore_database(
        settings.mongodb_uri,
        str(folder / files.DATABASE_FILE),
        manifest["database"],
        target.name,
    )
    restored = mongo.count_documents(target)
    if restored != manifest["collections"]:
        raise BackupError(
            f"The restored database does not match the backup: {restored} against "
            f"{manifest['collections']}. Do not use it."
        )
    _timed(timings, "database", step)

    step = time.perf_counter()
    count = files.unpack_files(folder / files.FILES_FILE, settings.file_storage_dir)
    if count != manifest["files"]["count"]:
        raise BackupError("The number of restored files does not match the backup.")
    _timed(timings, "files", step)

    step = time.perf_counter()
    lines = files.merge_ledgers(
        [folder / files.LEDGER_FILE, *extra_ledgers], settings.deletion_ledger_copy
    )
    _timed(timings, "ledger", step)

    step = time.perf_counter()
    prepare_database(replay=False)
    _timed(timings, "indexes", step)

    step = time.perf_counter()
    try:
        replay = account_deletion_service.replay_from_copy()
    except (PyMongoError, OSError, LedgerCopyDamagedError) as exc:
        raise BackupError(
            f"The deletion replay FAILED ({type(exc).__name__}). DO NOT open the app. Fix the "
            "cause, then run: uv run python -m app.worker --replay-deletions"
        ) from exc
    _timed(timings, "deletion_replay", step)
    timings["total"] = round(time.perf_counter() - start, 3)

    result = {
        "backup": folder.name,
        "taken_at": manifest["created_at"],
        "target_database": target.name,
        "collections_restored": restored,
        "files_restored": count,
        "ledger_lines": lines,
        "deletion_replay": {
            "requests": replay.requests,
            "ledger_rows_restored": replay.rows_restored,
            "records_removed": replay.records_removed,
        },
        "timings_seconds": timings,
        "restore_limit_seconds": RESTORE_LIMIT_SECONDS,
        "within_limit": timings["total"] <= RESTORE_LIMIT_SECONDS,
    }
    if report is not None:
        report.write_text(json.dumps(result, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return result


# ---- command line ------------------------------------------------------------------------------


def _status() -> int:
    backups = files.list_backups(_backup_dir())
    if not backups:
        print("No finished backup. The 24-hour recovery point is NOT met.", file=sys.stderr)
        return 1
    newest = backups[-1]
    age = files.utc_now() - newest.created_at
    print(
        f"{len(backups)} backup(s). Newest: {newest.path.name}, "
        f"{age.total_seconds() / 3600:.1f} h old"
    )
    if age > RECOVERY_POINT:
        print("Older than 24 hours: the recovery point is NOT met. Run create.", file=sys.stderr)
        return 1
    return 0


def ledger_sync(destination: Path) -> int:
    """Merge the live deletion ledger copy into `destination` (a second, off-host copy).

    Lines are only ever added, so running it from an older machine cannot undo a newer copy."""
    live = get_settings().deletion_ledger_copy
    if destination.resolve() == live.resolve():
        raise BackupError("The destination is the live ledger copy itself. Give another file.")
    files.ensure_outside_git(destination.parent, REPO_ROOT, _git_ignores(destination.parent))
    lines = files.merge_ledgers([live], destination)
    print(
        f"{destination} now holds {lines} ledger line(s); "
        f"the live copy has {files.count_lines(live)}."
    )
    return 0


def _list() -> int:
    now = files.utc_now()
    for info in files.list_backups(_backup_dir()):
        manifest = info.manifest
        age_days = (now - info.created_at).total_seconds() / 86400
        print(
            f"{info.path.name}  {age_days:5.1f} d old  db '{manifest['database']}'  "
            f"{sum(manifest['collections'].values())} documents  "
            f"{manifest['files']['count']} files  {manifest['ledger_lines']} ledger lines"
        )
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Back up and restore CSS Compass AI data.")
    commands = parser.add_subparsers(dest="command", required=True)
    create = commands.add_parser("create", help="back up now, then rotate old backups")
    create.add_argument("--no-rotate", action="store_true", help="do not remove old backups")
    commands.add_parser("status", help="newest backup; exit 1 when older than 24 hours")
    commands.add_parser("list", help="finished backups")
    verify = commands.add_parser("verify", help="check a backup's checksums")
    verify.add_argument("backup", help="latest, a folder name or a path")
    rotate = commands.add_parser("rotate", help="remove backups older than 30 days")
    rotate.add_argument("--dry-run", action="store_true", help="only list what would go")
    sync = commands.add_parser(
        "ledger-sync", help="merge the deletion ledger into an off-host copy"
    )
    sync.add_argument("destination", type=Path, help="the off-host ledger file (created if new)")
    restore = commands.add_parser("restore", help="restore into a clean target")
    restore.add_argument("backup", help="latest, a folder name or a path")
    restore.add_argument("--confirm-target", required=True, metavar="NAME", help="target database")
    restore.add_argument(
        "--extra-ledger",
        action="append",
        default=[],
        type=Path,
        metavar="FILE",
        help="a newer off-host copy of the deletion ledger to merge in (repeatable)",
    )
    restore.add_argument("--report", type=Path, metavar="FILE", help="write timings as JSON")
    args = parser.parse_args(argv)
    try:
        if args.command == "create":
            info = create_backup()
            removed = [] if args.no_rotate else files.rotate(info.path.parent, files.utc_now())
            _print_created(info, removed)
            return 0
        if args.command == "status":
            return _status()
        if args.command == "list":
            return _list()
        if args.command == "verify":
            folder = files.resolve_backup(_backup_dir(), args.backup)
            manifest = files.verify_backup(folder)
            print(f"{folder.name}: checksums match ({manifest['created_at'][:19]}Z).")
            return 0
        if args.command == "ledger-sync":
            return ledger_sync(args.destination)
        if args.command == "rotate":
            removed = files.rotate(_backup_dir(), files.utc_now(), dry_run=args.dry_run)
            verb = "Would remove" if args.dry_run else "Removed"
            print(
                f"{verb} {len(removed)} backup(s) older than 30 days: {', '.join(removed) or '-'}"
            )
            return 0
        result = restore_backup(args.backup, args.confirm_target, args.extra_ledger, args.report)
    except (BackupError, PyMongoError, OSError) as exc:
        print(f"Backup stopped: {exc}", file=sys.stderr)
        return 1
    timings = result["timings_seconds"]
    print(f"Collections restored: {sum(result['collections_restored'].values())} documents")
    print(
        f"Private files restored: {result['files_restored']}; "
        f"ledger lines: {result['ledger_lines']}"
    )
    print(f"Deletion replay: {result['deletion_replay']}")
    print(f"Timings (s): {timings}")
    print("READY: the deletion replay finished. The restored data is safe to use.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
