"""A1.13 (NFR-09, BR-13): the parts of backup and restore that need no MongoDB tools.

Private files, the deletion ledger merge, rotation, the manifest checks and the Git guard.
All data is synthetic and lives in pytest's temporary folders.
"""

import io
import os
import tarfile
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from scripts import backup
from scripts import backup_files as files
from scripts.backup_files import BackupError

KEY_A = "0123456789abcdef0123456789abcdef"
KEY_B = "fedcba9876543210fedcba9876543210"
NOW = datetime(2026, 12, 27, 12, 0, tzinfo=UTC)


def fake_backup(directory: Path, age: timedelta, finished: bool = True) -> Path:
    """A folder shaped like a backup `age` old. Its folder date is today, to prove the age
    comes from the manifest."""
    created = NOW - age
    folder = directory / files.backup_name(created)
    folder.mkdir(parents=True)
    for name in files.ARTIFACTS:
        (folder / name).write_bytes(b"x")
    if finished:
        manifest = {
            "format": files.FORMAT,
            "created_at": created.isoformat(),
            "artifacts": {name: files.describe(folder / name) for name in files.ARTIFACTS},
        }
        files.write_manifest(folder, manifest)
    return folder


# ---- private files ---------------------------------------------------------------------------


@pytest.mark.parametrize("preexisting", [True, False])
def test_pack_and_unpack_keeps_only_stored_pdfs(tmp_path: Path, preexisting: bool) -> None:
    source = tmp_path / "files"
    source.mkdir()
    (source / f"{KEY_A}.pdf").write_bytes(b"%PDF one")
    (source / f"{KEY_B}.pdf").write_bytes(b"%PDF two")
    (source / "notes.txt").write_text("not a stored file")
    (source / f"{KEY_A}.part").write_bytes(b"half an upload")
    stored = files.pack_files(source, tmp_path / "files.tar")
    assert stored == {"count": 2, "bytes": 16}

    target = tmp_path / "restored"
    if preexisting:
        target.mkdir()
    assert files.unpack_files(tmp_path / "files.tar", target) == 2
    assert sorted(p.name for p in target.iterdir()) == [f"{KEY_A}.pdf", f"{KEY_B}.pdf"]
    assert (target / f"{KEY_A}.pdf").read_bytes() == b"%PDF one"


def test_missing_file_folder_is_an_empty_archive(tmp_path: Path) -> None:
    assert files.pack_files(tmp_path / "nothing", tmp_path / "files.tar")["count"] == 0
    assert files.unpack_files(tmp_path / "files.tar", tmp_path / "out") == 0


def _tar_with(path: Path, name: str, data: bytes = b"x", kind: bytes = tarfile.REGTYPE) -> None:
    with tarfile.open(path, "w") as archive:
        info = tarfile.TarInfo(name)
        info.size = len(data)
        info.type = kind
        archive.addfile(info, io.BytesIO(data))


@pytest.mark.parametrize("name", ["../escape.pdf", "/abs.pdf", "sub/dir.pdf", "notes.txt"])
def test_unpack_refuses_anything_but_a_plain_stored_pdf(tmp_path: Path, name: str) -> None:
    _tar_with(tmp_path / "bad.tar", name)
    with pytest.raises(BackupError, match="unexpected entry"):
        files.unpack_files(tmp_path / "bad.tar", tmp_path / "out")
    assert not (tmp_path / "out").exists()
    assert not (tmp_path / "escape.pdf").exists()


def test_unpack_refuses_a_link_member(tmp_path: Path) -> None:
    _tar_with(tmp_path / "bad.tar", f"{KEY_A}.pdf", b"", tarfile.SYMTYPE)
    with pytest.raises(BackupError, match="unexpected entry"):
        files.unpack_files(tmp_path / "bad.tar", tmp_path / "out")


def test_unpack_refuses_a_folder_that_is_not_empty(tmp_path: Path) -> None:
    files.pack_files(tmp_path / "none", tmp_path / "files.tar")
    target = tmp_path / "out"
    target.mkdir()
    (target / f"{KEY_A}.pdf").write_bytes(b"live file")
    with pytest.raises(BackupError, match="not empty"):
        files.unpack_files(tmp_path / "files.tar", target)
    assert (target / f"{KEY_A}.pdf").read_bytes() == b"live file"


# ---- deletion ledger -------------------------------------------------------------------------


def test_ledger_merge_is_a_union_that_never_loses_a_line(tmp_path: Path) -> None:
    newer = tmp_path / "newer.jsonl"
    newer.write_text('{"n": 1}\n{"n": 2}\n{"n": 3}\n')  # off-host copy: knows request 3
    older = tmp_path / "older.jsonl"
    older.write_text('{"n": 1}\n{"n": 2}\n')  # the backup's copy
    target = tmp_path / "target.jsonl"
    target.write_text('{"n": 2}\n{"n": 4}\n')  # already on the new host

    assert files.merge_ledgers([older, newer], target) == 4
    lines = target.read_text().splitlines()
    assert sorted(lines) == ['{"n": 1}', '{"n": 2}', '{"n": 3}', '{"n": 4}']
    assert lines[:2] == ['{"n": 2}', '{"n": 4}']  # what the target had stays first
    assert files.merge_ledgers([older], target) == 4  # repeating changes nothing
    assert target.read_text().splitlines() == lines


def test_ledger_merge_skips_a_torn_last_line_and_a_missing_file(tmp_path: Path) -> None:
    torn = tmp_path / "torn.jsonl"
    torn.write_text('{"n": 1}\n{"n": 2')  # a crash mid-write: never acknowledged
    target = tmp_path / "target.jsonl"
    assert files.merge_ledgers([torn, tmp_path / "missing.jsonl"], target) == 1
    assert target.read_text() == '{"n": 1}\n'


def test_ledger_merge_of_nothing_makes_an_empty_ledger(tmp_path: Path) -> None:
    target = tmp_path / "target.jsonl"
    assert files.merge_ledgers([tmp_path / "missing.jsonl"], target) == 0
    assert target.read_text() == ""


# ---- rotation, manifest, listing -------------------------------------------------------------


def test_rotation_removes_backups_older_than_thirty_days_only(tmp_path: Path) -> None:
    fresh = fake_backup(tmp_path, timedelta(hours=3))
    edge = fake_backup(tmp_path, timedelta(days=29, hours=23))
    old = fake_backup(tmp_path, timedelta(days=30, hours=1))
    ancient = fake_backup(tmp_path, timedelta(days=90))
    for folder in (old, ancient):  # new file dates must not save an expired backup
        os.utime(folder, (NOW.timestamp(), NOW.timestamp()))
    foreign = tmp_path / "my-own-notes"
    foreign.mkdir()
    (foreign / "keep.txt").write_text("not ours")
    lookalike = tmp_path / f"{files.PREFIX}20200101T000000Z"  # our name, but no manifest
    lookalike.mkdir()

    assert files.rotate(tmp_path, NOW, dry_run=True) == sorted([old.name, ancient.name])
    assert old.exists() and ancient.exists()  # a dry run removes nothing
    assert files.rotate(tmp_path, NOW) == sorted([old.name, ancient.name])
    assert fresh.exists() and edge.exists()
    assert not old.exists() and not ancient.exists()
    assert foreign.exists() and lookalike.exists()


def test_rotation_clears_only_stale_unfinished_backups(tmp_path: Path) -> None:
    stale = tmp_path / f"{files.TEMP_PREFIX}one"
    recent = tmp_path / f"{files.TEMP_PREFIX}two"
    stale.mkdir()
    recent.mkdir()
    two_days_ago = (NOW - timedelta(days=2)).timestamp()
    os.utime(stale, (two_days_ago, two_days_ago))
    os.utime(recent, (NOW.timestamp(), NOW.timestamp()))
    assert files.rotate(tmp_path, NOW) == [stale.name]
    assert recent.exists()


def test_list_ignores_unfinished_and_unreadable_backups(tmp_path: Path) -> None:
    done = fake_backup(tmp_path, timedelta(hours=1))
    fake_backup(tmp_path, timedelta(hours=2), finished=False)
    broken = fake_backup(tmp_path, timedelta(hours=3))
    (broken / files.MANIFEST_FILE).write_text("{not json")
    assert [info.path for info in files.list_backups(tmp_path)] == [done]


def test_verify_detects_a_damaged_or_missing_artifact(tmp_path: Path) -> None:
    folder = tmp_path / "b"
    folder.mkdir()
    files.pack_files(tmp_path / "none", folder / files.FILES_FILE)
    (folder / files.DATABASE_FILE).write_bytes(b"dump")
    (folder / files.LEDGER_FILE).write_text("")
    manifest = {
        "format": files.FORMAT,
        "created_at": NOW.isoformat(),
        "artifacts": {name: files.describe(folder / name) for name in files.ARTIFACTS},
    }
    files.write_manifest(folder, manifest)
    files.verify_backup(folder)

    (folder / files.DATABASE_FILE).write_bytes(b"dumq")  # same size, one byte changed
    with pytest.raises(BackupError, match="damaged"):
        files.verify_backup(folder)
    (folder / files.DATABASE_FILE).unlink()
    with pytest.raises(BackupError, match="missing"):
        files.verify_backup(folder)


def test_resolve_backup_finds_latest_a_name_and_a_path(tmp_path: Path) -> None:
    older = fake_backup(tmp_path, timedelta(days=2))
    newer = fake_backup(tmp_path, timedelta(hours=1))
    assert files.resolve_backup(tmp_path, "latest") == newer
    assert files.resolve_backup(tmp_path, older.name) == older
    assert files.resolve_backup(tmp_path, str(newer)) == newer
    with pytest.raises(BackupError):
        files.resolve_backup(tmp_path, "css-compass-backup-19990101T000000Z")
    with pytest.raises(BackupError, match="No finished backup"):
        files.resolve_backup(tmp_path / "empty", "latest")


# ---- Git guard -------------------------------------------------------------------------------


def test_backups_inside_the_repository_need_git_to_ignore_them(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    inside = repo / "backups"
    files.ensure_outside_git(inside, repo, ignored=True)
    with pytest.raises(BackupError, match="out of Git"):
        files.ensure_outside_git(inside, repo, ignored=False)
    with pytest.raises(BackupError, match="out of Git"):
        files.ensure_outside_git(inside, repo, ignored=None)  # Git could not be asked
    files.ensure_outside_git(tmp_path / "elsewhere", repo, ignored=False)  # outside: fine


def test_the_default_backup_folder_is_ignored_by_git() -> None:
    from app.config import Settings

    default = Settings.model_fields["backup_dir"].default
    assert backup._git_ignores(Path(default)) in (True, None)  # None only if git is missing
    assert Path(default).resolve().is_relative_to(backup.REPO_ROOT / "backend" / "storage")
