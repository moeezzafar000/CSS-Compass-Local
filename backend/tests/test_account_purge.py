"""A1.3 (FR-077, BR-13, NFR-16, FT-22, BRT-10, IT-08): the purge that really deletes an account.

All data here is synthetic and lives in the `_test` database; the ledger copy is a temp file.
"""

import json
import logging
from collections.abc import Callable, Iterator
from datetime import timedelta

import pytest
from bson import ObjectId
from pymongo.errors import ConnectionFailure

from app.repositories import deletion_ledger, private_records
from app.services import account_deletion_service as deletion
from app.services.clock import utc_now
from tests.conftest import EMAIL, PASSWORD
from tests.factories.learning import (
    T1,
    A,
    make_marked_attempt,
    make_resource,
    make_subject,
    question,
)
from tests.factories.practice import make_question

OTHER = "student2@example.test"
# Every collection that holds one student's private records, and the field that ties them.
PRIVATE = {
    "users": "_id",
    "sessions": "user_id",
    "consents": "user_id",
    "bookmarks": "user_id",
    "activity_events": "user_id",
    "attempts": "user_id",
    "evaluations": "user_id",
    "recommendation_snapshots": "user_id",
    "review_requests": "user_id",
}
SHARED = ("subjects", "resources", "question_versions")


@pytest.fixture(autouse=True)
def _collections(db) -> Iterator[None]:
    for name in (
        "activity_events",
        "recommendation_snapshots",
        "review_requests",
        "subjects",
        "topics",
        "worker_state",
    ):
        db.drop_collection(name)
    make_subject(db)
    make_resource(db, A[1], "NOTE", [T1])
    make_question(db, 1)
    yield
    db.drop_collection("worker_state")


def seed_private(db, user_id: ObjectId) -> ObjectId:
    """One of everything a student owns. Returns the attempt id."""
    now = utc_now()
    db.bookmarks.insert_one({"user_id": user_id, "resource_id": ObjectId(A[1]), "created_at": now})
    db.activity_events.insert_one(
        {"user_id": user_id, "resource_id": ObjectId(A[1]), "event": "OPENED", "at": now}
    )
    db.consents.insert_one(
        {
            "user_id": user_id,
            "purpose": "RESEARCH",
            "policy_version": "test-1",
            "decision": True,
            "at": now,
            "withdrawn_at": None,
        }
    )
    item = {"question_id": question(1), "type": "MCQ", "topic_ids": [T1], "max_mark": 1}
    attempt_id = make_marked_attempt(db, user_id, [{**item, "mark": 1}], revisions=2)
    db.review_requests.insert_one(
        {"user_id": user_id, "attempt_id": attempt_id, "state": "PENDING", "active": True}
    )
    # A1.19: the stored reason of a recommendation (references and numbers, no answer text).
    db.recommendation_snapshots.insert_one(
        {"user_id": user_id, "fingerprint": str(attempt_id), "created_at": now, "items": []}
    )
    return attempt_id


def counts(db, user_id: ObjectId) -> dict[str, int]:
    return {name: db[name].count_documents({field: user_id}) for name, field in PRIVATE.items()}


def shared_counts(db) -> dict[str, int]:
    return {name: db[name].count_documents({}) for name in SHARED}


@pytest.fixture
def two_students(client, register, login, db) -> dict[str, ObjectId]:
    """Two synthetic students with private data; the first one is signed in on `client`."""
    for email in (OTHER, EMAIL):
        assert register(email=email).status_code == 201
        assert login(email=email).status_code == 200
    ids = {email: db.users.find_one({"email_normalized": email})["_id"] for email in (EMAIL, OTHER)}
    for user_id in ids.values():
        seed_private(db, user_id)
    return ids


@pytest.fixture
def request_deletion(client, login) -> Callable[[], dict]:
    def _request() -> dict:
        csrf = {"X-CSRF-Token": login().json()["csrf_token"]}
        body = {"password": PASSWORD, "confirm": "DELETE"}
        response = client.request("DELETE", "/api/v1/me", json=body, headers=csrf)
        assert response.status_code == 202, response.text
        return response.json()

    return _request


def copy_lines(path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def snapshot(db) -> dict[str, list[dict]]:
    """A stand-in for a database backup: every document of every collection."""
    return {name: list(db[name].find()) for name in db.list_collection_names()}


def restore(db, backup: dict[str, list[dict]]) -> None:
    """A stand-in for restoring that backup over the live database."""
    for name in db.list_collection_names():
        db[name].delete_many({})
    for name, documents in backup.items():
        if documents:
            db[name].insert_many(documents)


# ---- the purge ---------------------------------------------------------------------------


def test_purge_removes_every_private_record_and_only_that_student(
    db, two_students, request_deletion, ledger_copy
) -> None:
    me, other = two_students[EMAIL], two_students[OTHER]
    assert all(counts(db, me).values())
    other_before, shared_before = counts(db, other), shared_counts(db)

    body = request_deletion()
    report = deletion.process_due()

    assert report.completed == 1
    assert counts(db, me) == dict.fromkeys(PRIVATE, 0)
    assert counts(db, other) == other_before
    assert db.users.find_one({"_id": other})["status"] == "ACTIVE"
    assert shared_counts(db) == shared_before

    entry = db.deletion_ledger.find_one({"_id": ObjectId(body["deletion_request_id"])})
    # Once DONE the row keeps only the six SRS fields.
    assert set(entry) == {
        "_id",
        "user_id",
        "requested_at",
        "completed_at",
        "backup_expiry_at",
        "state",
    }
    assert entry["state"] == "DONE"
    assert entry["completed_at"] - entry["requested_at"] < timedelta(days=7)
    assert entry["backup_expiry_at"] == entry["completed_at"] + timedelta(days=35)

    events = [line["event"] for line in copy_lines(ledger_copy)]
    assert events == ["REQUESTED", "DONE"]
    done = db.audit_events.find_one({"action": "ACCOUNT_DELETION_COMPLETED"})
    assert done["entity_id"] == entry["_id"]


def test_purge_frees_the_email_and_the_old_sessions_stay_dead(
    client, db, two_students, request_deletion, register, login
) -> None:
    old_token = client.cookies["session"]
    request_deletion()
    deletion.process_due()

    client.cookies.set("session", old_token)
    assert client.get("/api/v1/me").status_code == 401
    assert login().status_code == 401
    # A new account with the same email is a different user and is left alone.
    assert register().status_code == 201
    new_id = db.users.find_one({"email_normalized": EMAIL})["_id"]
    assert new_id != two_students[EMAIL]
    assert deletion.process_due().completed == 0
    assert db.users.find_one({"_id": new_id})["status"] == "ACTIVE"


def test_purge_runs_once_even_if_asked_twice(db, two_students, request_deletion) -> None:
    request_deletion()
    assert deletion.process_due().completed == 1
    assert deletion.process_due().completed == 0
    assert db.deletion_ledger.count_documents({}) == 1
    assert db.audit_events.count_documents({"action": "ACCOUNT_DELETION_COMPLETED"}) == 1


def test_only_one_worker_can_claim_a_request(db, two_students, request_deletion) -> None:
    request_deletion()
    now = utc_now()
    first = deletion_ledger.claim_next(now, now + timedelta(minutes=5), "token-a")
    second = deletion_ledger.claim_next(now, now + timedelta(minutes=5), "token-b")
    assert first is not None
    assert second is None
    # A worker that crashed holding the lease loses it once the lease runs out.
    later = now + timedelta(minutes=6)
    reclaimed = deletion_ledger.claim_next(later, later + timedelta(minutes=5), "token-c")
    assert reclaimed is not None and reclaimed["_id"] == first["_id"]
    assert not deletion_ledger.mark_done(first["_id"], "token-a", later, later)


def test_a_failure_part_way_is_retried_and_then_finishes(
    db, two_students, request_deletion, monkeypatch, caplog
) -> None:
    me, other = two_students[EMAIL], two_students[OTHER]
    other_before = counts(db, other)
    body = request_deletion()
    real_delete = private_records._delete_many

    def _fail_on_attempts(collection: str, query: dict) -> int:
        if collection == "attempts":
            raise ConnectionFailure("lost the database")
        return real_delete(collection, query)

    monkeypatch.setattr(private_records, "_delete_many", _fail_on_attempts)
    with caplog.at_level(logging.WARNING, logger="app.services.account_deletion_service"):
        report = deletion.process_due()
    assert report.completed == 0 and report.retried == 1
    assert "ConnectionFailure" in caplog.text
    assert EMAIL not in caplog.text  # logs carry ids, never personal data

    entry = db.deletion_ledger.find_one()
    assert entry["state"] == "REQUESTED"
    assert entry["retry_count"] == 1
    assert entry["last_error"] == "ConnectionFailure"
    assert entry["lease_until"] is None
    assert entry["next_retry_at"] > utc_now()
    left = counts(db, me)
    assert left["bookmarks"] == 0  # deleted before the failure
    assert left["attempts"] == 1 and left["users"] == 1  # still there, so the retry must run
    assert db.users.find_one({"_id": me})["status"] == "PENDING_DELETION"

    # Not due yet: nothing happens.
    monkeypatch.setattr(private_records, "_delete_many", real_delete)
    assert deletion.process_due().completed == 0
    # Once due, the retry finishes the job.
    report = deletion.process_due(now=entry["next_retry_at"] + timedelta(seconds=1))
    assert report.completed == 1
    assert counts(db, me) == dict.fromkeys(PRIVATE, 0)
    assert counts(db, other) == other_before
    assert db.deletion_ledger.find_one({"_id": ObjectId(body["deletion_request_id"])})["state"] == (
        "DONE"
    )


def test_retry_delay_grows_and_is_capped() -> None:
    delays = [deletion.retry_delay(n) for n in range(1, 12)]
    assert delays[0] == timedelta(seconds=30)
    assert delays == sorted(delays)
    assert max(delays) == timedelta(hours=1)


def test_an_overdue_request_is_logged_as_an_error(
    db, two_students, request_deletion, monkeypatch, caplog
) -> None:
    request_deletion()

    def _down(collection: str, query: dict) -> int:
        raise ConnectionFailure("down")

    monkeypatch.setattr(private_records, "_delete_many", _down)
    late = utc_now() + timedelta(days=8)
    with caplog.at_level(logging.ERROR, logger="app.services.account_deletion_service"):
        assert deletion.process_due(now=late).retried == 1
    assert "overdue" in caplog.text.lower()


def test_a_record_written_during_the_purge_is_caught(
    db, two_students, request_deletion, monkeypatch
) -> None:
    """An in-flight marking result that lands after the delete must not survive."""
    me = two_students[EMAIL]
    request_deletion()
    real_delete = private_records._delete_many
    inserted = []

    def _late_write(collection: str, query: dict) -> int:
        deleted = real_delete(collection, query)
        if collection == "users" and not inserted:
            inserted.append(db.evaluations.insert_one({"user_id": me, "attempt_id": ObjectId()}))
        return deleted

    monkeypatch.setattr(private_records, "_delete_many", _late_write)
    report = deletion.process_due()
    monkeypatch.setattr(private_records, "_delete_many", real_delete)
    assert report.completed == 0 and report.retried == 1
    assert db.deletion_ledger.find_one()["last_error"] == "RecordsRemainError"
    later = db.deletion_ledger.find_one()["next_retry_at"] + timedelta(seconds=1)
    assert deletion.process_due(now=later).completed == 1
    assert counts(db, me) == dict.fromkeys(PRIVATE, 0)


def test_evaluations_of_the_students_attempts_go_even_without_a_user_id(
    db, two_students, request_deletion
) -> None:
    me = two_students[EMAIL]
    attempt_id = db.attempts.find_one({"user_id": me})["_id"]
    db.evaluations.insert_one({"attempt_id": attempt_id, "revision": 9})
    request_deletion()
    assert deletion.process_due().completed == 1
    assert db.evaluations.count_documents({"attempt_id": attempt_id}) == 0


def test_an_active_account_is_never_purged(db, two_students, caplog) -> None:
    """A ledger row whose account is ACTIVE (a rolled-back request) must not delete anything."""
    me = two_students[EMAIL]
    before = counts(db, me)
    now = utc_now()
    deletion_ledger.insert(
        {
            "user_id": me,
            "requested_at": now,
            "completed_at": None,
            "backup_expiry_at": None,
            "state": "REQUESTED",
            "retry_count": 0,
            "next_retry_at": now,
            "lease_until": None,
        }
    )
    with caplog.at_level(logging.ERROR, logger="app.services.account_deletion_service"):
        report = deletion.process_due()
    assert report.completed == 0 and report.skipped == 1
    assert counts(db, me) == before
    assert db.deletion_ledger.find_one()["last_error"] == "AccountNotPendingDeletionError"


@pytest.mark.parametrize("user_id", [None, "", "0" * 24, {"$exists": True}])
def test_purge_refuses_anything_but_an_object_id(db, two_students, user_id) -> None:
    """`{"user_id": None}` would match every document without the field."""
    before = {name: db[name].count_documents({}) for name in PRIVATE}
    with pytest.raises(TypeError):
        private_records.delete_for_user(user_id)
    with pytest.raises(TypeError):
        private_records.remaining_for_user(user_id)
    assert {name: db[name].count_documents({}) for name in PRIVATE} == before


def test_an_open_request_never_expires_from_the_ledger(db, two_students, request_deletion) -> None:
    request_deletion()
    entry = db.deletion_ledger.find_one()
    assert entry["backup_expiry_at"] is None  # the TTL index ignores rows without a date
    assert db.deletion_ledger.index_information()["backup_expiry_at_1"]["expireAfterSeconds"] == 0


def test_marking_an_attempt_of_a_deleted_student_is_harmless(
    client, db, two_students, request_deletion
) -> None:
    from app.services import assessment_engine

    me = two_students[EMAIL]
    db.attempts.update_one(
        {"user_id": me},
        {"$set": {"status": "SUBMITTED", "lease_until": utc_now() - timedelta(seconds=1)}},
    )
    request_deletion()
    assert deletion.process_due().completed == 1
    assessment_engine.run_cycle()
    assert counts(db, me) == dict.fromkeys(PRIVATE, 0)


# ---- restore replay (BRT-10, IT-08, FT-22) -----------------------------------------------


def test_restoring_an_old_backup_then_replaying_deletes_the_student_again(
    db, two_students, request_deletion, ledger_copy
) -> None:
    me, other = two_students[EMAIL], two_students[OTHER]
    backup = snapshot(db)  # taken before the request, so its ledger has no row for it
    body = request_deletion()
    deletion.process_due()
    other_after_purge = counts(db, other)

    restore(db, backup)
    assert counts(db, me)["attempts"] == 1  # the restore brought the data back
    assert db.deletion_ledger.count_documents({}) == 0

    report = deletion.replay_from_copy()

    assert report.requests == 1 and report.rows_restored == 1
    assert counts(db, me) == dict.fromkeys(PRIVATE, 0)
    assert counts(db, other) == other_after_purge
    entry = db.deletion_ledger.find_one()
    assert str(entry["_id"]) == body["deletion_request_id"]
    assert entry["state"] == "DONE"
    # The copy already said DONE, so no second DONE line.
    assert [line["event"] for line in copy_lines(ledger_copy)] == ["REQUESTED", "DONE"]


def test_restoring_a_backup_taken_mid_request_is_replayed_too(
    db, two_students, request_deletion
) -> None:
    me = two_students[EMAIL]
    request_deletion()
    backup = snapshot(db)  # ledger row REQUESTED, data still there
    deletion.process_due()
    restore(db, backup)

    assert deletion.replay_from_copy().requests == 1
    assert counts(db, me) == dict.fromkeys(PRIVATE, 0)
    assert db.deletion_ledger.find_one()["state"] == "DONE"


def test_replay_runs_at_start_up_before_the_service_is_used(
    db, two_students, request_deletion
) -> None:
    from app.services.startup import prepare_database

    me = two_students[EMAIL]
    backup = snapshot(db)
    request_deletion()
    deletion.process_due()
    restore(db, backup)

    prepare_database()

    assert counts(db, me) == dict.fromkeys(PRIVATE, 0)


def test_replay_is_safe_to_repeat_and_a_no_op_without_a_copy(
    db, two_students, request_deletion, ledger_copy
) -> None:
    other = two_students[OTHER]
    assert not ledger_copy.exists()
    assert deletion.replay_from_copy().requests == 0
    request_deletion()
    deletion.process_due()
    before = counts(db, other)
    for _ in range(2):
        assert deletion.replay_from_copy().requests == 1
    assert counts(db, other) == before
    assert db.deletion_ledger.count_documents({}) == 1


def test_a_torn_last_line_is_tolerated_but_other_damage_stops_replay(
    db, two_students, request_deletion, ledger_copy
) -> None:
    request_deletion()
    deletion.process_due()
    with ledger_copy.open("a", encoding="utf-8") as handle:
        handle.write('{"v": 1, "event": "REQ')  # a crash mid-write
    assert deletion.replay_from_copy().requests == 1
    # The next append starts on its own line.
    from app.repositories import deletion_ledger_copy

    deletion_ledger_copy.append({"v": 1, "event": "DONE", "request_id": "x", "user_id": "y"})
    assert ledger_copy.read_text(encoding="utf-8").splitlines()[-1].startswith('{"v": 1')

    ledger_copy.write_text("not json\n" + ledger_copy.read_text(encoding="utf-8"))
    with pytest.raises(deletion_ledger_copy.LedgerCopyDamagedError):
        deletion.replay_from_copy()


def test_compaction_drops_only_requests_past_their_backup_expiry(
    db, two_students, request_deletion, ledger_copy
) -> None:
    request_deletion()
    deletion.process_due()
    expiry = db.deletion_ledger.find_one()["backup_expiry_at"]

    assert deletion.replay_from_copy(compact=True).compacted == 0
    assert len(copy_lines(ledger_copy)) == 2
    report = deletion.replay_from_copy(now=expiry + timedelta(seconds=1), compact=True)
    assert report.compacted == 1
    assert copy_lines(ledger_copy) == []


def test_the_copy_never_holds_personal_content(db, two_students, request_deletion, ledger_copy):
    request_deletion()
    deletion.process_due()
    text = ledger_copy.read_text(encoding="utf-8")
    for secret in (EMAIL, PASSWORD, "Test Student", "SECRET-KEY-DO-NOT-LEAK"):
        assert secret not in text
    allowed = {"v", "event", "request_id", "user_id", "at", "backup_expiry_at"}
    assert all(set(line) <= allowed for line in copy_lines(ledger_copy))


# ---- the worker ---------------------------------------------------------------------------


def test_the_worker_cycle_runs_the_purge(db, two_students, request_deletion) -> None:
    from app.worker.__main__ import _cycle

    me = two_students[EMAIL]
    request_deletion()
    _cycle()
    assert counts(db, me) == dict.fromkeys(PRIVATE, 0)


def test_the_worker_keeps_going_when_the_purge_fails(
    db, two_students, request_deletion, monkeypatch
) -> None:
    from app.worker import __main__ as worker

    request_deletion()

    def _down(now=None, limit=5):
        raise ConnectionFailure("down")

    monkeypatch.setattr(deletion, "process_due", _down)
    worker._cycle()  # logged, not raised


def test_worker_replay_command_exit_codes(db, two_students, request_deletion, ledger_copy):
    from app.worker.__main__ import main

    me = two_students[EMAIL]
    backup = snapshot(db)
    request_deletion()
    deletion.process_due()
    restore(db, backup)

    with pytest.raises(SystemExit) as ok:
        main(["--replay-deletions"])
    assert ok.value.code == 0
    assert counts(db, me) == dict.fromkeys(PRIVATE, 0)

    ledger_copy.write_text("damaged\n{}\n")
    with pytest.raises(SystemExit) as failed:
        main(["--replay-deletions"])
    assert failed.value.code == 1


def test_ledger_has_the_claim_index(db) -> None:
    info = db.deletion_ledger.index_information()
    assert info["state_1_next_retry_at_1"]["key"] == [("state", 1), ("next_retry_at", 1)]


def test_every_indexed_per_user_collection_is_in_the_purge() -> None:
    """A new collection keyed by user_id must be added to private_records.BY_USER (or here,
    with a reason, if it is not private)."""
    from app.db import indexes

    not_private = {"deletion_ledger"}  # the ledger itself; holds no personal content
    keyed = {
        spec.collection for spec in indexes.INDEXES if any(key == "user_id" for key, _ in spec.keys)
    }
    assert keyed - not_private <= set(private_records.COLLECTIONS)
    assert set(PRIVATE) == set(private_records.COLLECTIONS)
