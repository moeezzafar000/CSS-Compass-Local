"""Backup folder contents, without MongoDB: private files, deletion ledger, manifest, rotation.

A backup is one folder, `css-compass-backup-<UTC time>`, holding `database.archive.gz`,
`files.tar`, `deletion-ledger.jsonl` and `manifest.json`. The manifest is written last, so a
folder without a valid manifest is an unfinished backup and is never restored or counted.
The manifest holds names, counts, sizes and checksums only, never personal content.
"""

import contextlib
import hashlib
import json
import os
import re
import shutil
import tarfile
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

FORMAT = 1
RETENTION = timedelta(days=30)  # SRS 3.9 and BR-13: backup files rotate after 30 days
PREFIX = "css-compass-backup-"
TEMP_PREFIX = ".incomplete-"
STALE_TEMP = timedelta(days=1)
DATABASE_FILE = "database.archive.gz"
FILES_FILE = "files.tar"
LEDGER_FILE = "deletion-ledger.jsonl"
MANIFEST_FILE = "manifest.json"
ARTIFACTS = (DATABASE_FILE, FILES_FILE, LEDGER_FILE)
_NAME = re.compile(rf"{PREFIX}\d{{8}}T\d{{6}}Z")
# The only files the app ever stores: <32 hex>.pdf (see repositories/private_files.py).
_PDF = re.compile(r"[0-9a-f]{32}\.pdf")


class BackupError(Exception):
    """A backup or restore step failed. The message says what to do next."""


@dataclass(frozen=True)
class BackupInfo:
    path: Path
    manifest: dict[str, Any]

    @property
    def created_at(self) -> datetime:
        return datetime.fromisoformat(self.manifest["created_at"])


def utc_now() -> datetime:
    return datetime.now(UTC)


def backup_name(now: datetime) -> str:
    return f"{PREFIX}{now.strftime('%Y%m%dT%H%M%SZ')}"


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def describe(path: Path) -> dict[str, Any]:
    return {"bytes": path.stat().st_size, "sha256": sha256_file(path)}


def restrict(path: Path) -> None:
    """Owner-only permissions. Backups hold student answers. No effect on Windows."""
    with contextlib.suppress(OSError):
        path.chmod(0o700 if path.is_dir() else 0o600)


# ---- private files ---------------------------------------------------------------------------


def pack_files(source: Path, tar_path: Path) -> dict[str, int]:
    """Every stored PDF into one tar. A missing folder is an empty archive (nothing uploaded)."""
    count = size = 0
    with tarfile.open(tar_path, "w") as archive:
        if source.is_dir():
            for entry in sorted(source.iterdir()):
                if entry.is_file() and not entry.is_symlink() and _PDF.fullmatch(entry.name):
                    archive.add(entry, arcname=entry.name, recursive=False)
                    count += 1
                    size += entry.stat().st_size
    restrict(tar_path)
    return {"count": count, "bytes": size}


def check_tar(tar_path: Path) -> int:
    """Count the files, and refuse anything that is not a plain stored PDF."""
    count = 0
    try:
        with tarfile.open(tar_path, "r") as archive:
            for member in archive:
                if not member.isfile() or not _PDF.fullmatch(member.name):
                    raise BackupError(f"{tar_path.name} holds an unexpected entry; not restoring.")
                count += 1
    except tarfile.TarError as exc:
        raise BackupError(f"{tar_path.name} cannot be read ({type(exc).__name__}).") from exc
    return count


def unpack_files(tar_path: Path, target: Path) -> int:
    """Restore the PDFs into a folder that is empty or does not exist yet."""
    check_tar(tar_path)
    require_empty_folder(target, "private file folder")
    # On Windows a 0700 ACL can exclude the restricted process that created it.
    # Inherit the private storage parent's ACL. POSIX still uses owner-only mode.
    target.mkdir(parents=True, exist_ok=True, mode=0o777 if os.name == "nt" else 0o700)
    count = 0
    with tarfile.open(tar_path, "r") as archive:
        for member in archive:
            source = archive.extractfile(member)
            if source is None:
                raise BackupError(f"{member.name} could not be read from {tar_path.name}.")
            destination = target / member.name
            with source, destination.open("xb") as out:
                shutil.copyfileobj(source, out)
            restrict(destination)
            count += 1
    return count


def require_empty_folder(path: Path, what: str) -> None:
    if path.exists() and (not path.is_dir() or any(path.iterdir())):
        raise BackupError(
            f"The {what} {path} is not empty. Restore goes into a clean target only: point "
            "FILE_STORAGE_DIR at an empty or new folder."
        )


# ---- deletion ledger -------------------------------------------------------------------------


def _complete_lines(path: Path) -> list[str]:
    """The lines of a ledger copy, minus a torn last line (its write never returned)."""
    if not path.exists():
        return []
    raw = path.read_text(encoding="utf-8")
    lines = raw.split("\n")
    if not raw.endswith("\n"):
        lines = lines[:-1]
    return [line for line in lines if line.strip()]


def count_lines(path: Path) -> int:
    return len(_complete_lines(path))


def merge_ledgers(sources: list[Path], target: Path) -> int:
    """Put every line of every source into `target`, once, keeping what `target` already has.

    A ledger line is an event that must never be lost, and replaying an event twice is safe, so
    the merge is a union: an older backup copy can add lines but never remove any, and a newer
    off-host copy can be merged in the same way. Returns how many lines the target ends with.
    """
    seen: set[str] = set()
    merged: list[str] = []
    for path in [target, *sources]:
        for line in _complete_lines(path):
            if line not in seen:
                seen.add(line)
                merged.append(line)
    target.parent.mkdir(parents=True, exist_ok=True, mode=0o777 if os.name == "nt" else 0o700)
    temp = target.with_suffix(".merge-tmp")
    with temp.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("".join(f"{line}\n" for line in merged))
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, target)
    restrict(target)
    return len(merged)


# ---- manifest, listing, checks, rotation -------------------------------------------------------


def write_manifest(folder: Path, manifest: dict[str, Any]) -> None:
    path = folder / MANIFEST_FILE
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    restrict(path)


def read_manifest(folder: Path) -> dict[str, Any]:
    try:
        manifest = json.loads((folder / MANIFEST_FILE).read_text(encoding="utf-8"))
        datetime.fromisoformat(manifest["created_at"])
        if manifest["format"] != FORMAT or not set(ARTIFACTS) <= set(manifest["artifacts"]):
            raise ValueError("unsupported manifest")
    except (OSError, ValueError, KeyError, TypeError) as exc:
        raise BackupError(
            f"{folder.name} has no valid manifest: it is not a finished backup."
        ) from exc
    return manifest


def list_backups(directory: Path) -> list[BackupInfo]:
    """Finished backups, oldest first. Anything else in the folder is left alone."""
    found = []
    if directory.is_dir():
        for entry in directory.iterdir():
            if entry.is_dir() and _NAME.fullmatch(entry.name):
                try:
                    found.append(BackupInfo(entry, read_manifest(entry)))
                except BackupError:
                    continue
    return sorted(found, key=lambda info: info.created_at)


def verify_backup(folder: Path) -> dict[str, Any]:
    """Every artifact present with the recorded size and checksum; the tar readable."""
    manifest = read_manifest(folder)
    for name in ARTIFACTS:
        path = folder / name
        if not path.is_file():
            raise BackupError(f"{folder.name} is missing {name}.")
        recorded = manifest["artifacts"][name]
        actual = describe(path)
        if actual != {"bytes": recorded["bytes"], "sha256": recorded["sha256"]}:
            raise BackupError(f"{folder.name}: {name} does not match its checksum; it is damaged.")
    check_tar(folder / FILES_FILE)
    return manifest


def resolve_backup(directory: Path, which: str) -> Path:
    """`latest`, a backup folder name inside the backup folder, or a path."""
    if which == "latest":
        backups = list_backups(directory)
        if not backups:
            raise BackupError(f"No finished backup in {directory}.")
        return backups[-1].path
    candidate = Path(which)
    if not candidate.is_absolute() and not candidate.exists():
        candidate = directory / which
    if not candidate.is_dir():
        raise BackupError(f"No backup folder {which}.")
    return candidate


def rotate(directory: Path, now: datetime, dry_run: bool = False) -> list[str]:
    """Delete finished backups older than 30 days, and unfinished ones older than a day.

    Only folders this script made are touched. Age comes from the manifest, not from the file
    system dates. Returns the names removed (or that would be removed).
    """
    removed: list[str] = []
    if not directory.is_dir():
        return removed
    doomed = [info.path for info in list_backups(directory) if now - info.created_at > RETENTION]
    for entry in directory.iterdir():
        if entry.is_dir() and entry.name.startswith(TEMP_PREFIX):
            modified = datetime.fromtimestamp(entry.stat().st_mtime, UTC)
            if now - modified > STALE_TEMP:
                doomed.append(entry)
    for path in doomed:
        removed.append(path.name)
        if not dry_run:
            shutil.rmtree(path)
    return sorted(removed)


def ensure_outside_git(directory: Path, repo_root: Path, ignored: bool | None) -> None:
    """Backups must never be committed: refuse a folder inside the repository unless Git
    ignores it. `ignored` is the answer of `git check-ignore` (None: Git could not be asked)."""
    resolved = directory.resolve()
    try:
        resolved.relative_to(repo_root.resolve())
    except ValueError:
        return
    if ignored is not True:
        raise BackupError(
            f"{directory} is inside the repository and Git does not ignore it. Backups hold "
            "student answers and must stay out of Git: set BACKUP_DIR to a folder outside "
            "the repository, or under the ignored backend/storage/."
        )
