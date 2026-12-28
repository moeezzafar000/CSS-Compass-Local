"""Account deletion (M01, API-06, FR-077, BR-13, NFR-16, UC-14).

1. `request_deletion` (DELETE /me): recent sign-in and password again, then the account is
   PENDING_DELETION, every session is revoked, consents are withdrawn, and the request goes
   into the deletion ledger and its off-database copy.
2. `process_due` (the worker, every cycle): deletes every private record of each requested
   account, then marks the ledger row DONE. Failures are retried with a growing delay and
   logged; a request past its seven days is logged as an error on every retry.
3. `replay_from_copy` (start-up of the API and worker, and `python -m app.worker
   --replay-deletions` after a restore): applies every request in the ledger copy again, so a
   restored backup cannot bring deleted accounts back.

Logs and the ledger carry ids, counts and error class names only, never personal content.
"""

import logging
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from bson import ObjectId
from bson.errors import InvalidId

from app.errors import AppError
from app.repositories import (
    audit_events,
    consents,
    deletion_ledger,
    deletion_ledger_copy,
    private_records,
    sessions,
    users,
)
from app.schemas.user import (
    DeleteAccountRequest,
    DeletionRequestResponse,
    DeletionState,
    UserStatus,
)
from app.services import auth_service
from app.services.auth_service import AuthContext
from app.services.clock import utc_now

logger = logging.getLogger(__name__)

COMPLETE_WITHIN = timedelta(days=7)  # BR-13, FR-077
# Backups rotate after 30 days (SRS data design); 5 days' margin. The DONE row, and its line
# in the ledger copy, must outlive every backup that may still hold the account.
BACKUP_RETENTION = timedelta(days=35)
LEASE = timedelta(minutes=5)
FIRST_RETRY = timedelta(seconds=30)
MAX_RETRY = timedelta(hours=1)
BATCH = 5
COPY_VERSION = 1


class RecordsRemainError(Exception):
    """Something was written for the account while the purge ran. The retry removes it."""


class AccountNotPendingDeletionError(Exception):
    """The account exists but is not PENDING_DELETION, so the worker will not delete it."""


@dataclass
class DeletionReport:
    completed: int = 0
    retried: int = 0
    skipped: int = 0


@dataclass
class ReplayReport:
    requests: int = 0
    rows_restored: int = 0
    records_removed: dict[str, int] = field(default_factory=dict)
    compacted: int = 0


# ---- 1. the request ------------------------------------------------------------------------


def request_deletion(
    auth: AuthContext, data: DeleteAccountRequest, client_ip: str
) -> DeletionRequestResponse:
    auth_service.confirm_recent_login(auth, data.password, client_ip)
    now = utc_now()
    complete_by = now + COMPLETE_WITHIN
    # No transactions: this one-document change is the gate, so only one request gets through.
    pending = UserStatus.PENDING_DELETION.value
    if users.set_status_if(auth.user_id, UserStatus.ACTIVE.value, pending, now) is None:
        raise AppError(409, "CONFLICT", "Deletion has already been requested.")
    try:
        request_id = deletion_ledger.insert(
            {
                "user_id": auth.user_id,
                "requested_at": now,
                "completed_at": None,
                "backup_expiry_at": None,  # set when DONE; until then the TTL ignores the row
                "state": DeletionState.REQUESTED.value,
                "retry_count": 0,
                "next_retry_at": now,
                "lease_until": None,
            }
        )
    except Exception:
        # Without a ledger row nothing would ever delete the account, so give it back.
        users.set_status_if(auth.user_id, pending, UserStatus.ACTIVE.value, now)
        raise
    try:
        deletion_ledger_copy.append(_copy_line("REQUESTED", request_id, auth.user_id, now))
    except OSError as exc:
        # Without the copy a restored backup could bring the account back: undo and refuse.
        deletion_ledger.delete(request_id)
        users.set_status_if(auth.user_id, pending, UserStatus.ACTIVE.value, now)
        logger.error("Deletion request %s refused, ledger copy not written: %s", request_id, exc)
        raise AppError(
            503,
            "DEPENDENCY_UNAVAILABLE",
            "Deletion could not be recorded. Try again shortly.",
            retryable=True,
        ) from exc
    sessions.revoke_all(auth.user_id, now)
    consents.withdraw_all(auth.user_id, now)
    _audit(auth.user_id, "ACCOUNT_DELETION_REQUESTED", request_id, now)
    return DeletionRequestResponse(
        deletion_request_id=str(request_id),
        state=DeletionState.REQUESTED,
        complete_by=complete_by,
    )


# ---- 2. the purge ----------------------------------------------------------------------------


def retry_delay(retry_count: int) -> timedelta:
    """30 s, 1 min, 2 min, ... capped at 1 hour. A request is never given up."""
    return min(FIRST_RETRY * (2 ** max(retry_count - 1, 0)), MAX_RETRY)


def process_due(now: datetime | None = None, limit: int = BATCH) -> DeletionReport:
    """Purge up to `limit` due requests. Database outages while claiming propagate."""
    now = utc_now() if now is None else now
    report = DeletionReport()
    for _ in range(limit):
        token = uuid.uuid4().hex
        entry = deletion_ledger.claim_next(now, now + LEASE, token)
        if entry is None:
            break
        try:
            _purge_claimed(entry, token, now)
            report.completed += 1
        except AccountNotPendingDeletionError as exc:
            _retry(entry, token, now, exc, level=logging.ERROR)
            report.skipped += 1
        except Exception as exc:  # noqa: BLE001 - every failure is retried, never lost
            _retry(entry, token, now, exc, level=logging.WARNING)
            report.retried += 1
    return report


def _purge_claimed(entry: dict, token: str, now: datetime) -> None:
    user_id = entry["user_id"]
    user = users.find_by_id(user_id)
    if user is not None and user.get("status") != UserStatus.PENDING_DELETION.value:
        raise AccountNotPendingDeletionError()
    removed = _purge(user_id)
    expiry = now + BACKUP_RETENTION
    deletion_ledger_copy.append(_copy_line("DONE", entry["_id"], user_id, now, expiry))
    if deletion_ledger.mark_done(entry["_id"], token, now, expiry):
        _audit(user_id, "ACCOUNT_DELETION_COMPLETED", entry["_id"], now)
        logger.info("Deletion request %s done: %s", entry["_id"], removed)


def _purge(user_id: ObjectId) -> dict[str, int]:
    removed = private_records.delete_for_user(user_id)
    left = private_records.remaining_for_user(user_id)
    if left:
        raise RecordsRemainError(left)
    return removed


def _retry(entry: dict, token: str, now: datetime, exc: Exception, level: int) -> None:
    retry_count = entry.get("retry_count", 0) + 1
    retry_at = now + retry_delay(retry_count)
    error = type(exc).__name__
    deletion_ledger.schedule_retry(entry["_id"], token, retry_count, retry_at, error)
    overdue = now > entry["requested_at"] + COMPLETE_WITHIN
    logger.log(
        logging.ERROR if overdue else level,
        "Deletion request %s failed (%s), retry %d at %s%s",
        entry["_id"],
        error,
        retry_count,
        retry_at.isoformat(),
        "; OVERDUE: past the seven-day limit" if overdue else "",
    )


# ---- 3. restore replay -----------------------------------------------------------------------


def replay_from_copy(now: datetime | None = None, compact: bool = False) -> ReplayReport:
    """Apply every request in the ledger copy again (BRT-10, IT-08). Safe to repeat.

    Run before a restored system is used. A missing ledger row is put back, every listed
    account's private records are deleted whatever its restored status, and the row is DONE.
    `compact` drops requests whose backups have all expired; only with the API and worker
    stopped. Raises LedgerCopyDamagedError rather than skipping an unreadable line.
    """
    now = utc_now() if now is None else now
    report = ReplayReport()
    requests, done_expiry = _requests_in_copy(deletion_ledger_copy.read_entries())
    for request_id, (user_id, requested_at) in requests.items():
        report.requests += 1
        restored = deletion_ledger.insert_if_missing(
            {
                "_id": request_id,
                "user_id": user_id,
                "requested_at": requested_at,
                "completed_at": None,
                "backup_expiry_at": None,
                "state": DeletionState.REQUESTED.value,
                "retry_count": 0,
                "next_retry_at": requested_at,
                "lease_until": None,
            }
        )
        report.rows_restored += int(restored)
        for collection, count in _purge(user_id).items():
            if count:
                report.records_removed[collection] = (
                    report.records_removed.get(collection, 0) + count
                )
        expiry = done_expiry.get(request_id)
        if expiry is None:
            expiry = now + BACKUP_RETENTION
            deletion_ledger_copy.append(_copy_line("DONE", request_id, user_id, now, expiry))
            done_expiry[request_id] = expiry
        if deletion_ledger.mark_done(request_id, None, now, expiry):
            _audit(user_id, "ACCOUNT_DELETION_REPLAYED", request_id, now)
    if compact:
        report.compacted = _compact(now)
    if report.requests:
        logger.info(
            "Deletion replay: %d requests, %d ledger rows restored, removed %s",
            report.requests,
            report.rows_restored,
            report.records_removed or "nothing",
        )
    return report


def _requests_in_copy(
    entries: list[dict],
) -> tuple[dict[ObjectId, tuple[ObjectId, datetime]], dict[ObjectId, datetime]]:
    requests: dict[ObjectId, tuple[ObjectId, datetime]] = {}
    done_expiry: dict[ObjectId, datetime] = {}
    for entry in entries:
        try:
            request_id, user_id = ObjectId(entry["request_id"]), ObjectId(entry["user_id"])
            at = datetime.fromisoformat(entry["at"])
        except (InvalidId, KeyError, TypeError, ValueError) as exc:
            raise deletion_ledger_copy.LedgerCopyDamagedError(
                "unreadable ledger copy entry"
            ) from exc
        if entry["event"] == "REQUESTED":
            requests.setdefault(request_id, (user_id, at))
        elif entry["event"] == "DONE":
            requests.setdefault(request_id, (user_id, at))
            done_expiry[request_id] = datetime.fromisoformat(entry["backup_expiry_at"])
    return requests, done_expiry


def _compact(now: datetime) -> int:
    entries = deletion_ledger_copy.read_entries()
    _, done_expiry = _requests_in_copy(entries)
    expired = {rid for rid, expiry in done_expiry.items() if expiry < now}
    if expired:
        kept = [e for e in entries if ObjectId(e["request_id"]) not in expired]
        deletion_ledger_copy.rewrite(kept)
    return len(expired)


# ---- helpers ---------------------------------------------------------------------------------


def _copy_line(
    event: str,
    request_id: ObjectId,
    user_id: ObjectId,
    at: datetime,
    backup_expiry_at: datetime | None = None,
) -> dict:
    line = {
        "v": COPY_VERSION,
        "event": event,
        "request_id": str(request_id),
        "user_id": str(user_id),
        "at": at.isoformat(),
    }
    if backup_expiry_at is not None:
        line["backup_expiry_at"] = backup_expiry_at.isoformat()
    return line


def _audit(user_id: ObjectId, action: str, request_id: ObjectId, now: datetime) -> None:
    audit_events.insert(
        {
            "actor_id": user_id,
            "action": action,
            "entity_type": "DELETION_REQUEST",
            "entity_id": request_id,
            "revision": None,
            "reason": None,
            "at": now,
        }
    )
