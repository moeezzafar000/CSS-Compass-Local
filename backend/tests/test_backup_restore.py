"""A1.13 (NFR-09, BR-13, NFR-16, IT-08): back up and restore with the real MongoDB Database Tools.

Skipped when `mongodump` or `mongorestore` is not on PATH (they are a separate download from
the server). All data is synthetic. The source is the `_test` database; the restore target is
a second throwaway database whose name also ends in `_test`, dropped afterwards.
"""

import json
import os
import shutil
from collections.abc import Callable, Iterator
from datetime import timedelta
from pathlib import Path

import pytest
from bson import ObjectId
from pymongo import MongoClient

from app.config import get_settings
from app.db import get_client, get_db
from app.repositories import deletion_ledger_copy, private_records
from app.services import account_deletion_service as deletion
from app.services.clock import utc_now
from scripts import backup
from scripts import backup_files as files
from scripts.backup_files import BackupError

pytestmark = pytest.mark.skipif(
    shutil.which("mongodump") is None or shutil.which("mongorestore") is None,
    reason="MongoDB Database Tools (mongodump, mongorestore) are not installed",
)

KEY_A = "0123456789abcdef0123456789abcdef"
KEY_B = "fedcba9876543210fedcba9876543210"


@pytest.fixture(autouse=True)
def backup_dir(tmp_path, monkeypatch) -> Iterator[Path]:
    directory = tmp_path / "backups"
    monkeypatch.setenv("BACKUP_DIR", str(directory))
    get_settings.cache_clear()
    yield directory
    get_settings.cache_clear()


@pytest.fixture
def switch(monkeypatch) -> Iterator[Callable[[str | None], str]]:
    """Point the app at another database (a clean restore target), then back."""
    source_uri = os.environ["MONGODB_URI"]
    base = source_uri.rsplit("/", 1)[0]
    targets: list[str] = []

    def to(name: str | None) -> str:
        uri = source_uri if name is None else f"{base}/{name}"
        if name is not None and name not in targets:
            assert name.endswith("_test")
            targets.append(name)
        monkeypatch.setenv("MONGODB_URI", uri)
        get_settings.cache_clear()
        get_client.cache_clear()
        return get_db().name

    yield to
    monkeypatch.setenv("MONGODB_URI", source_uri)
    get_settings.cache_clear()
    get_client.cache_clear()
    with MongoClient(source_uri) as raw:
        for name in targets:
            raw.drop_database(name)


def student(db, label: str) -> ObjectId:
    """One synthetic student with a record in several private collections."""
    user_id = ObjectId()
    db.users.insert_one(
        {"_id": user_id, "email_normalized": f"{label}@example.test", "status": "ACTIVE"}
    )
    db.bookmarks.insert_one(
        {"user_id": user_id, "resource_id": ObjectId(), "created_at": utc_now()}
    )
    db.attempts.insert_one({"user_id": user_id, "state": "SUBMITTED"})
    # A1.19: a stored recommendation record is private data too (references and numbers only).
    db.recommendation_snapshots.insert_one(
        {"user_id": user_id, "fingerprint": label, "created_at": utc_now(), "items": []}
    )
    db.sessions.insert_one({"user_id": user_id, "token_hash": f"{label}-secret"})
    return user_id


def request_deletion_line(user_id: ObjectId) -> dict:
    """The ledger copy line the API writes when a student confirms deletion (A1.3)."""
    return deletion._copy_line("REQUESTED", ObjectId(), user_id, utc_now())


def private_counts(db, user_id: ObjectId) -> dict[str, int]:
    return {
        name: db[name].count_documents({field: user_id}) for name, field in private_records.BY_USER
    }


# ---- create ----------------------------------------------------------------------------------


def test_create_backs_up_database_files_and_ledger(
    db, storage_dir: Path, ledger_copy: Path
) -> None:
    student(db, "one")
    storage_dir.mkdir(parents=True)
    (storage_dir / f"{KEY_A}.pdf").write_bytes(b"%PDF synthetic")
    deletion_ledger_copy.append(request_deletion_line(ObjectId()))

    info = backup.create_backup()

    assert info.path.parent == get_settings().backup_dir
    assert sorted(p.name for p in info.path.iterdir()) == sorted(
        [*files.ARTIFACTS, files.MANIFEST_FILE]
    )
    manifest = files.verify_backup(info.path)
    assert manifest["database"] == db.name
    assert manifest["collections"]["users"] == 1
    assert manifest["collections"]["recommendation_snapshots"] == 1
    assert "sessions" not in manifest["collections"]  # sign-ins are never backed up
    assert manifest["excluded_collections"] == ["sessions"]
    assert manifest["files"] == {"count": 1, "bytes": 14}
    assert manifest["ledger_lines"] == 1
    assert manifest["expires_at"] > manifest["created_at"]
    assert set(manifest) == {
        "format", "id", "created_at", "expires_at", "database", "server_version", "tools",
        "excluded_collections", "collections", "files", "ledger_lines", "artifacts",
        "timings_seconds",
    }  # fmt: skip
    for key in ("email", "token", "password", "answer"):  # names, counts and checksums only
        assert key not in json.dumps(manifest)
    assert not list(info.path.parent.glob(f"{files.TEMP_PREFIX}*"))
    assert ledger_copy.read_text() == (info.path / files.LEDGER_FILE).read_text()


def test_create_does_not_change_the_live_data(db, storage_dir: Path, ledger_copy: Path) -> None:
    student(db, "one")
    deletion_ledger_copy.append(request_deletion_line(ObjectId()))
    before = ledger_copy.read_text()
    backup.create_backup()
    assert db.users.count_documents({}) == 1 and db.sessions.count_documents({}) == 1
    assert ledger_copy.read_text() == before


@pytest.mark.skipif(os.name == "nt", reason="POSIX file modes")
def test_backup_files_are_owner_only(db) -> None:
    info = backup.create_backup()
    assert info.path.parent.stat().st_mode & 0o077 == 0
    assert info.path.stat().st_mode & 0o077 == 0
    assert all(p.stat().st_mode & 0o077 == 0 for p in info.path.iterdir())


def test_a_failed_backup_leaves_nothing_and_rotates_nothing(
    db, backup_dir: Path, monkeypatch, capsys
) -> None:
    old = backup_dir / f"{files.PREFIX}20200101T000000Z"
    old.mkdir(parents=True)
    (old / files.MANIFEST_FILE).write_text(
        json.dumps(
            {
                "format": files.FORMAT,
                "created_at": "2020-01-01T00:00:00+00:00",
                "artifacts": {name: {} for name in files.ARTIFACTS},
            }
        )
    )
    monkeypatch.setattr(shutil, "which", lambda name: None)  # tools "not installed"

    assert backup.main(["create"]) == 1
    assert "mongodump was not found" in capsys.readouterr().err
    assert sorted(p.name for p in backup_dir.iterdir()) == [old.name]  # no half backup, no rotation


def test_create_then_rotate_removes_only_expired_backups(db, backup_dir: Path) -> None:
    ancient = backup_dir / f"{files.PREFIX}20200101T000000Z"
    ancient.mkdir(parents=True)
    (ancient / files.MANIFEST_FILE).write_text(
        json.dumps(
            {
                "format": files.FORMAT,
                "created_at": "2020-01-01T00:00:00+00:00",
                "artifacts": {name: {} for name in files.ARTIFACTS},
            }
        )
    )
    assert backup.main(["create"]) == 0
    names = [p.name for p in backup_dir.iterdir()]
    assert ancient.name not in names and len(names) == 1


def test_status_reports_the_twenty_four_hour_recovery_point(db, backup_dir: Path, capsys) -> None:
    assert backup.main(["status"]) == 1  # nothing yet
    info = backup.create_backup()
    assert backup.main(["status"]) == 0
    manifest = json.loads((info.path / files.MANIFEST_FILE).read_text())
    manifest["created_at"] = (utc_now() - timedelta(hours=25)).isoformat()
    files.write_manifest(info.path, manifest)
    assert backup.main(["status"]) == 1
    assert "NOT met" in capsys.readouterr().err


# ---- restore ---------------------------------------------------------------------------------


def test_restore_replays_deletions_so_deleted_accounts_stay_deleted(
    db, switch, storage_dir: Path, ledger_copy: Path, tmp_path: Path, monkeypatch
) -> None:
    """IT-08 / BRT-10 on a clean target: A asks to be deleted after the backup was taken."""
    kept, deleted = student(db, "kept"), student(db, "deleted")
    storage_dir.mkdir(parents=True)
    (storage_dir / f"{KEY_A}.pdf").write_bytes(b"%PDF synthetic")
    info = backup.create_backup()  # holds both students
    source = db.name
    # Afterwards the deletion is requested; the newest copy of the ledger is off-host.
    offhost = tmp_path / "offhost-ledger.jsonl"
    offhost.write_text(json.dumps(request_deletion_line(deleted)) + "\n")

    target = switch(f"{source}_restore_test")
    restored_files = tmp_path / "restored-files"
    restored_ledger = tmp_path / "restored-ledger.jsonl"
    monkeypatch.setenv("FILE_STORAGE_DIR", str(restored_files))
    monkeypatch.setenv("DELETION_LEDGER_COPY", str(restored_ledger))
    get_settings.cache_clear()
    report = tmp_path / "report.json"
    result = backup.restore_backup(info.path.name, target, [offhost], report)

    restored = get_db()
    assert restored.name == target != source
    assert sum(private_counts(restored, deleted).values()) == 0  # not brought back
    assert (
        private_counts(restored, kept)["users"] == 1
        and private_counts(restored, kept)["attempts"] == 1
    )
    # The recommendation records come back for the kept student and not for the deleted one.
    assert private_counts(restored, kept)["recommendation_snapshots"] == 1
    assert restored.recommendation_snapshots.count_documents({"user_id": deleted}) == 0
    assert restored.sessions.count_documents({}) == 0  # nobody is signed in after a restore
    assert (restored_files / f"{KEY_A}.pdf").read_bytes() == b"%PDF synthetic"
    row = restored.deletion_ledger.find_one({"user_id": deleted})
    assert row is not None and row["state"] == "DONE"
    assert result["deletion_replay"]["requests"] == 1
    assert result["deletion_replay"]["ledger_rows_restored"] == 1
    assert restored_ledger.read_text().count("REQUESTED") == 1
    assert json.loads(report.read_text())["within_limit"] is True
    assert set(result["timings_seconds"]) >= {"verify", "database", "files", "deletion_replay"}
    # The source database was never touched by the restore.
    switch(None)
    assert private_counts(get_db(), deleted)["users"] == 1


def test_restore_keeps_a_newer_ledger_already_on_the_host(
    db, switch, ledger_copy: Path, tmp_path: Path, monkeypatch
) -> None:
    """A restore never rolls the ledger back: the lines already there stay, backup lines join."""
    deleted = student(db, "deleted")
    backup.create_backup()
    newer = tmp_path / "newer-ledger.jsonl"
    newer.write_text(json.dumps(request_deletion_line(deleted)) + "\n")

    target = switch(f"{db.name}_restore_test")
    monkeypatch.setenv("FILE_STORAGE_DIR", str(tmp_path / "rf"))
    monkeypatch.setenv("DELETION_LEDGER_COPY", str(newer))  # the host's own, newer ledger
    get_settings.cache_clear()
    backup.restore_backup("latest", target, [], None)

    assert sum(private_counts(get_db(), deleted).values()) == 0
    assert newer.read_text().count("REQUESTED") == 1


def test_restore_into_the_same_database_name_on_a_clean_server(
    db, tmp_path: Path, monkeypatch
) -> None:
    """The real recovery: the database is gone, so restore into the same (now empty) name."""
    student(db, "one")
    info = backup.create_backup()
    name = db.name
    get_client().drop_database(name)
    monkeypatch.setenv("FILE_STORAGE_DIR", str(tmp_path / "rf"))
    get_settings.cache_clear()
    backup.restore_backup(info.path.name, name, [], None)
    assert get_db().users.count_documents({}) == 1


def test_restoring_an_old_backup_upgrades_its_title_only_search_index(
    db, tmp_path: Path, monkeypatch
) -> None:
    """A1.17: a backup made before note-text search carries `title_text`; the restore's index
    step replaces it, because MongoDB allows only one text index per collection."""
    db.drop_collection("resources")
    db.resources.create_index([("title", "text")])
    db.resources.insert_one({"title": "Water notes", "body_markdown": "reservoir", "status": "X"})
    info = backup.create_backup()
    name = db.name
    get_client().drop_database(name)
    monkeypatch.setenv("FILE_STORAGE_DIR", str(tmp_path / "rf"))
    get_settings.cache_clear()
    backup.restore_backup(info.path.name, name, [], None)
    restored = get_db().resources
    assert "title_text" not in restored.index_information()
    assert "resources_text_v3" in restored.index_information()
    assert restored.count_documents({"$text": {"$search": "reservoir"}}) == 1


def test_restore_refuses_a_target_that_is_not_clean(
    db, switch, tmp_path: Path, monkeypatch
) -> None:
    student(db, "one")
    info = backup.create_backup()
    monkeypatch.setenv("FILE_STORAGE_DIR", str(tmp_path / "rf"))
    get_settings.cache_clear()

    with pytest.raises(BackupError, match="not empty"):  # the live database itself
        backup.restore_backup(info.path.name, db.name, [], None)
    assert db.users.count_documents({}) == 1  # untouched, not dropped

    target = switch(f"{db.name}_restore_test")
    get_db().stray.insert_one({"x": 1})
    with pytest.raises(BackupError, match="not empty"):
        backup.restore_backup(info.path.name, target, [], None)
    assert get_db().users.count_documents({}) == 0  # nothing was restored into it

    get_client().drop_database(target)
    folder = tmp_path / "rf"
    folder.mkdir()
    (folder / f"{KEY_B}.pdf").write_bytes(b"live file")
    with pytest.raises(BackupError, match="not empty"):
        backup.restore_backup(info.path.name, target, [], None)
    assert (folder / f"{KEY_B}.pdf").read_bytes() == b"live file"
    assert target not in get_client().list_database_names()


def test_restore_needs_the_target_name_typed_in_full(
    db, switch, tmp_path: Path, monkeypatch
) -> None:
    info = backup.create_backup()
    target = switch(f"{db.name}_restore_test")
    monkeypatch.setenv("FILE_STORAGE_DIR", str(tmp_path / "rf"))
    get_settings.cache_clear()
    with pytest.raises(BackupError, match="typed in full"):
        backup.restore_backup(info.path.name, "something_else", [], None)
    assert target not in get_client().list_database_names()


def test_restore_refuses_a_damaged_backup_before_touching_anything(
    db, switch, tmp_path: Path, monkeypatch
) -> None:
    student(db, "one")
    info = backup.create_backup()
    archive = info.path / files.DATABASE_FILE
    data = bytearray(archive.read_bytes())
    data[len(data) // 2] ^= 0xFF
    archive.write_bytes(bytes(data))

    target = switch(f"{db.name}_restore_test")
    monkeypatch.setenv("FILE_STORAGE_DIR", str(tmp_path / "rf"))
    get_settings.cache_clear()
    with pytest.raises(BackupError, match="damaged"):
        backup.restore_backup(info.path.name, target, [], None)
    assert target not in get_client().list_database_names()
    assert not (tmp_path / "rf").exists()
    assert backup.main(["verify", info.path.name]) == 1


def test_a_damaged_ledger_copy_stops_the_restore_with_a_clear_message(
    db, switch, tmp_path: Path, monkeypatch
) -> None:
    info = backup.create_backup()
    target = switch(f"{db.name}_restore_test")
    bad = tmp_path / "bad-ledger.jsonl"
    bad.write_text("{not json}\n" + json.dumps(request_deletion_line(ObjectId())) + "\n")
    monkeypatch.setenv("FILE_STORAGE_DIR", str(tmp_path / "rf"))
    get_settings.cache_clear()
    with pytest.raises(BackupError, match="DO NOT open the app"):
        backup.restore_backup(info.path.name, target, [bad], None)


# ---- ledger-sync -----------------------------------------------------------------------------


def test_ledger_sync_only_ever_adds_lines(ledger_copy: Path, tmp_path: Path, capsys) -> None:
    first, second = request_deletion_line(ObjectId()), request_deletion_line(ObjectId())
    deletion_ledger_copy.append(first)
    offsite = tmp_path / "offsite" / "deletion-ledger.jsonl"
    assert backup.main(["ledger-sync", str(offsite)]) == 0
    assert len(offsite.read_text().splitlines()) == 1

    # The off-host copy learned a line this machine does not have; a later sync keeps it.
    with offsite.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(second) + "\n")
    deletion_ledger_copy.append(request_deletion_line(ObjectId()))
    assert backup.main(["ledger-sync", str(offsite)]) == 0
    assert len(offsite.read_text().splitlines()) == 3
    assert backup.main(["ledger-sync", str(offsite)]) == 0  # repeating adds nothing
    assert len(offsite.read_text().splitlines()) == 3
    assert backup.main(["ledger-sync", str(ledger_copy)]) == 1  # not onto itself
    assert "live ledger copy itself" in capsys.readouterr().err
