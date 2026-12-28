"""M09 marking worker logic (SRS Algorithm 5.2, simplified per decision D4).

One polling cycle (`run_cycle`):
1. record the worker heartbeat (API-53 /health/ready shows it);
2. freeze overdue timed attempts (M03 `sweep_overdue`), so unattended attempts get marked;
3. mirror any committed result the evaluations collection does not have yet (crash recovery);
4. claim and mark up to `batch` SUBMITTED attempts, one at a time.

Marking an attempt: claim with a fresh lease token (120 s), grade every frozen question
(`assessment_rules`), commit status + overall mark + the result into the attempt in ONE update
that matches the token, then copy the result into `evaluations` (unique attempt/revision,
so a replay is a no-op) and clear the pending copy. A failure retries after 5, 15 and 45 s and
then sets EVALUATION_FAILED. A mark that does not exist stays null; nothing becomes 0.

A1.10: a failing feedback model must not cost the student the objective marks. On the last
try a model failure no longer fails the attempt: the written answers get FEEDBACK_UNAVAILABLE
(reason `model_failed`, mark null) and the MCQ and short-answer marks are committed. Any
other failure (the database, a crash) still ends in EVALUATION_FAILED.
"""

import hashlib
import json
import logging
import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

from app.repositories import attempts, evaluations
from app.services import assessment_rules, assessment_semantic, readiness, writing_checks
from app.services import attempts as attempt_service
from app.services.clock import utc_now

logger = logging.getLogger(__name__)

LEASE = timedelta(seconds=120)
RENEW_AFTER = timedelta(seconds=30)  # semantic marking can be slow: renew the lease
RETRY_DELAYS = (timedelta(seconds=5), timedelta(seconds=15), timedelta(seconds=45))
BATCH = 20
MIRROR_BATCH = 50
CONFIG_HASH = hashlib.sha256(
    json.dumps(
        {
            "engine": assessment_rules.ENGINE_VERSION,
            "short": assessment_rules.SHORT_RULE_VERSION,
            "semantic": assessment_semantic.CONFIG_ID,
            "writing": writing_checks.WRITING_CHECK_VERSION,
        },
        sort_keys=True,
    ).encode()
).hexdigest()


@dataclass(frozen=True)
class CycleReport:
    swept: int
    mirrored: int
    marked: int
    retried: int
    failed: int


class LeaseLostError(Exception):
    """Another worker owns the attempt now; this run's result must be discarded."""


class LeaseKeeper:
    """Called after each question: renews the 120 s lease once 30 s have passed since the
    last renewal, so a slow model run never lets a second worker claim the attempt."""

    def __init__(self, attempt_id: Any, token: str) -> None:
        self.attempt_id, self.token, self.renewed = attempt_id, token, utc_now()

    def __call__(self) -> None:
        now = utc_now()
        if now - self.renewed < RENEW_AFTER:
            return
        if not attempts.renew_lease(self.attempt_id, self.token, now, now + LEASE):
            raise LeaseLostError
        self.renewed = now


def build_evaluation(
    attempt: dict[str, Any], now: datetime, after_item: Any = None, final_try: bool = False
) -> dict[str, Any]:
    """The evaluation document for the attempt's next revision (pure apart from `now`)."""
    items = assessment_rules.grade_attempt(attempt, after_item, final_try)
    # A fully answered choice section excludes the options the student did not select.
    omitted = set()
    responses = {r["question_id"]: r for r in attempt.get("responses") or []}
    for section in (attempt.get("paper") or {}).get("sections", []):
        if section["compulsory"]:
            continue
        ids = set(section["question_ids"])
        chosen = {qid for qid in ids if responses.get(qid, {}).get("selected_option_id") is not None
                  or (responses.get(qid, {}).get("answer_text") or "").strip()}
        if len(chosen) == section["attempt"]:
            omitted.update(ids - chosen)
    counted = [i for i in items if i["question_id"] not in omitted]
    status, overall = assessment_rules.summarise(counted)
    # Journal entries are excluded from ordinary practice totals. In a timed
    # paper an unscored supplement represents required written marks.
    if attempt.get("paper") and any(i.get("item_status")==assessment_rules.NOT_MARKED for i in counted):
        status, overall = "COMPLETED_PARTIAL", None
    return {
        "attempt_id": attempt["_id"],
        "user_id": attempt["user_id"],
        "revision": (attempt.get("evaluation_revision") or 0) + 1,
        "status": status,
        "config_hash": CONFIG_HASH,
        "engine_version": assessment_rules.ENGINE_VERSION,
        "result_items": items,
        "overall_mark": overall,
        "max_mark": attempt.get("max_mark"),
        "created_at": now,
    }


def mirror(attempt_id: Any, evaluation: dict[str, Any]) -> None:
    """Copy a committed result into the history collection, then clear the pending copy."""
    evaluations.insert_once(evaluation)
    attempts.clear_mirror(attempt_id, evaluation["revision"])


def mirror_pending(limit: int = MIRROR_BATCH) -> int:
    done = 0
    for attempt in attempts.find_mirror_pending(limit):
        pending = attempt.get("pending_evaluation")
        if pending is None:
            logger.error("Attempt %s is mirror_pending with no pending result", attempt["_id"])
            continue
        mirror(attempt["_id"], pending)
        done += 1
    return done


def _fail_or_retry(attempt: dict[str, Any], token: str, error: str, now: datetime) -> str:
    retries = attempt.get("retry_count") or 0
    if retries >= len(RETRY_DELAYS):
        attempts.mark_failed(attempt["_id"], token, error)
        logger.error("Attempt %s: EVALUATION_FAILED after %d retries", attempt["_id"], retries)
        return "failed"
    attempts.schedule_retry(attempt["_id"], token, retries + 1, now + RETRY_DELAYS[retries], error)
    return "retried"


def process(attempt: dict[str, Any], token: str) -> str:
    """Mark one claimed attempt. Returns "marked", "retried", "failed" or "lost"."""
    now = utc_now()
    if (attempt.get("retry_count") or 0) > len(RETRY_DELAYS):
        # Reclaimed after too many crashed runs (see attempts.claim_next).
        attempts.mark_failed(attempt["_id"], token, "worker_stopped_repeatedly")
        return "failed"
    final_try = (attempt.get("retry_count") or 0) >= len(RETRY_DELAYS)
    try:
        keeper = LeaseKeeper(attempt["_id"], token)
        evaluation = build_evaluation(attempt, now, keeper, final_try)
        committed = attempts.commit_evaluation(attempt["_id"], token, utc_now(), evaluation)
    except LeaseLostError:
        logger.warning("Attempt %s: lease lost while marking, result discarded", attempt["_id"])
        return "lost"
    except Exception as exc:  # any failure: bounded retry, never a fake mark
        logger.exception("Attempt %s: marking failed", attempt["_id"])
        return _fail_or_retry(attempt, token, type(exc).__name__, now)
    if committed is None:
        logger.warning("Attempt %s: lease lost, result discarded", attempt["_id"])
        return "lost"
    mirror(attempt["_id"], evaluation)
    return "marked"


def mark_next() -> str | None:
    """Claim and mark one attempt. None when nothing is due."""
    now, token = utc_now(), uuid.uuid4().hex
    attempt = attempts.claim_next(now, now + LEASE, token)
    if attempt is None:
        return None
    return process(attempt, token)


def run_cycle(batch: int = BATCH) -> CycleReport:
    readiness.record_worker_heartbeat()
    swept = attempt_service.sweep_overdue()
    mirrored = mirror_pending()
    counts = {"marked": 0, "retried": 0, "failed": 0, "lost": 0}
    for _ in range(batch):
        outcome = mark_next()
        if outcome is None:
            break
        counts[outcome] += 1
    return CycleReport(swept, mirrored, counts["marked"], counts["retried"], counts["failed"])
