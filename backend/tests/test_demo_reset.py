"""A1.13 (M11): the demo reset builds on the A1.8 guards and also clears what a demo leaves
outside MongoDB (its stored PDFs and its deletion ledger copy), only in a demo-only setup.

Databases end in _test; storage and ledger are pytest's temporary paths (never the defaults).
"""

from pathlib import Path

import pytest
from bson import ObjectId

from app.config import Settings, get_settings
from app.repositories import deletion_ledger_copy
from app.services import account_deletion_service as deletion
from app.services.clock import utc_now
from scripts import demo_reset, seed

KEY = "0123456789abcdef0123456789abcdef"


@pytest.fixture
def demo(db, storage_dir: Path, ledger_copy: Path, capsys):
    """A demo database after one reset, with a stored PDF and a stale ledger line."""
    assert demo_reset.main(["--confirm-reset", db.name]) == 0
    storage_dir.mkdir(parents=True, exist_ok=True)
    (storage_dir / f"{KEY}.pdf").write_bytes(b"%PDF synthetic")
    (storage_dir / f"{KEY}.part").write_bytes(b"half an upload")
    (storage_dir / "readme.txt").write_text("not something the app stored")
    capsys.readouterr()
    return db


def test_reset_restores_the_placeholder_demo_and_clears_files_and_ledger(
    demo, storage_dir: Path, ledger_copy: Path, capsys
) -> None:
    demo.users.update_one(
        {"email_normalized": "student1@example.test"}, {"$set": {"status": "PENDING_DELETION"}}
    )
    demo.stray.insert_one({"x": 1})
    ledger_copy.write_text("a line from an earlier demo\n")

    assert demo_reset.main(["--confirm-reset", demo.name]) == 0

    out = capsys.readouterr().out
    assert "Cleared 2 stored PDF(s) and the ledger copy." in out
    assert not ledger_copy.exists()
    assert sorted(p.name for p in storage_dir.iterdir()) == ["readme.txt"]  # only app files go
    assert "stray" not in demo.list_collection_names()
    student = demo.users.find_one({"email_normalized": "student1@example.test"})
    assert student["status"] == "ACTIVE"  # a fresh demo account
    assert demo.resources.count_documents({"status": "PUBLISHED"}) > 0


def test_a_demo_account_deleted_in_an_earlier_demo_is_not_purged_after_the_reset(
    demo, ledger_copy: Path
) -> None:
    """Why the ledger is cleared: seeded accounts keep the same id, so a stale ledger line would
    delete the new demo student again at the next start-up."""
    student = demo.users.find_one({"email_normalized": "student1@example.test"})["_id"]
    deletion_ledger_copy.append(deletion._copy_line("REQUESTED", ObjectId(), student, utc_now()))
    assert demo_reset.main(["--confirm-reset", demo.name]) == 0
    deletion.replay_from_copy()  # what the API and the worker do at start-up
    assert demo.users.count_documents({"_id": student}) == 1


def test_dry_run_changes_nothing(demo, storage_dir: Path, ledger_copy: Path, capsys) -> None:
    ledger_copy.write_text("kept\n")
    demo.stray.insert_one({"x": 1})
    assert demo_reset.main(["--dry-run", "--confirm-reset", demo.name]) == 0
    assert "Would also clear" in capsys.readouterr().out
    assert ledger_copy.read_text() == "kept\n"
    assert (storage_dir / f"{KEY}.pdf").exists()
    assert demo.stray.count_documents({}) == 1


def test_the_a18_guards_still_apply(demo, storage_dir: Path, ledger_copy: Path, capsys) -> None:
    ledger_copy.write_text("kept\n")
    assert demo_reset.main(["--confirm-reset", "not_the_name"]) == 1  # typed name must match
    demo.users.insert_one({"email_normalized": "real.person@gmail.test", "status": "ACTIVE"})
    assert demo_reset.main(["--confirm-reset", demo.name]) == 1  # a real account is in there
    assert "not a demo account" in capsys.readouterr().err
    assert ledger_copy.read_text() == "kept\n"  # nothing was cleared by either refusal
    assert (storage_dir / f"{KEY}.pdf").exists()


def test_a_database_not_marked_as_demo_or_test_is_refused(
    monkeypatch, storage_dir: Path, ledger_copy: Path, capsys
) -> None:
    monkeypatch.setenv("MONGODB_URI", "mongodb://localhost:27017/css_compass_a113_live")
    get_settings.cache_clear()
    from app.db import get_client

    get_client.cache_clear()
    try:
        assert demo_reset.main(["--confirm-reset", "css_compass_a113_live"]) == 1
    finally:
        get_client.cache_clear()
    assert "not marked as disposable" in capsys.readouterr().err


@pytest.mark.parametrize("name", ["FILE_STORAGE_DIR", "DELETION_LEDGER_COPY"])
def test_default_storage_locations_are_refused(db, monkeypatch, capsys, name: str) -> None:
    default = Settings.model_fields[name.lower()].default
    monkeypatch.setenv(name, str(default))
    get_settings.cache_clear()
    assert demo_reset.main(["--confirm-reset", db.name]) == 1
    assert f"{name} is the default location" in capsys.readouterr().err


def test_the_demo_reset_never_removes_other_files(tmp_path: Path) -> None:
    folder = tmp_path / "files"
    folder.mkdir()
    (folder / "important.pdf").write_bytes(b"not an app-named file")
    (folder / "sub").mkdir()
    ledger = tmp_path / "ledger.jsonl"
    assert demo_reset.clear_outside_database(folder, ledger) == (0, False)
    assert (folder / "important.pdf").exists() and (folder / "sub").is_dir()


def test_seed_reset_guard_is_the_one_reused() -> None:
    assert demo_reset.seed is seed and seed.is_disposable("css_compass_demo")
    assert not seed.is_disposable("css_compass")
