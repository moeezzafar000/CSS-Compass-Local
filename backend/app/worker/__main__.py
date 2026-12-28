"""`python -m app.worker`: the polling loop. Logic lives in services.assessment_engine
(marking) and services.retrieval (M08 search data)."""

import argparse
import logging
import sys
import time

from pymongo.errors import PyMongoError

from app.ai.encoder import get_encoder
from app.ai.errors import ModelUnavailableError
from app.ai.text_windows import get_nlp
from app.config import get_settings
from app.repositories.deletion_ledger_copy import LedgerCopyDamagedError
from app.services import account_deletion_service, assessment_engine, retrieval
from app.services.startup import prepare_database

logger = logging.getLogger("app.worker")

SEARCH_SYNC_SECONDS = 30.0  # M08: how often newly published or withdrawn material is picked up
# A1.22: indexing time per cycle. Marking waits for it, and MCQ results must come within 3 s
# (NFR-02), so a large batch of new material is indexed a little at a time between markings.
SEARCH_SYNC_BUDGET_SECONDS = 0.5
_last_search_sync: float | None = None
_search_progress: retrieval.SyncReport | None = None  # totals of a sync spread over cycles


def _cycle() -> None:
    try:
        report = assessment_engine.run_cycle()
    except PyMongoError as exc:  # MongoDB down: log, wait, try again next cycle
        logger.warning("Worker cycle skipped, MongoDB unavailable: %s", exc)
        return
    if report.swept or report.mirrored or report.marked or report.retried or report.failed:
        logger.info("Worker cycle: %s", report)
    _process_deletions()
    _sync_search_data()


def _process_deletions() -> None:
    """A1.3: purge accounts whose deletion was requested. Failures are retried by the ledger;
    here a database or disk outage is logged and never stops the worker."""
    try:
        report = account_deletion_service.process_due()
    except (PyMongoError, OSError) as exc:
        logger.warning("Account deletions skipped this cycle: %s", exc)
        return
    if report.completed or report.retried or report.skipped:
        logger.info("Account deletions: %s", report)


def _replay_deletions(compact: bool) -> int:
    """`--replay-deletions`: run after restoring a backup, before students use the app."""
    prepare_database(replay=False)
    try:
        report = account_deletion_service.replay_from_copy(compact=compact)
    except (PyMongoError, OSError, LedgerCopyDamagedError) as exc:
        logger.error("Deletion replay FAILED, do not open the app yet: %s", exc)
        return 1
    logger.info("Deletion replay finished: %s", report)
    return 0


def _report(**state):
    from app.db import get_db
    try:
        get_db().worker_state.update_one({"_id":"worker"},{"$set":state},upsert=True)
    except PyMongoError:
        logger.warning("Worker status update failed")


def _sync_search_data(now: float | None = None) -> None:
    """M08: index newly published resources and drop withdrawn ones, at most every 30 s.

    Marking comes first each cycle, and indexing stops after SEARCH_SYNC_BUDGET_SECONDS; what is
    left goes on next cycle, without the 30 s wait. A failure is logged and never stops the
    worker.
    """
    global _last_search_sync, _search_progress
    now = time.monotonic() if now is None else now
    if _last_search_sync is not None and now - _last_search_sync < SEARCH_SYNC_SECONDS:
        return
    _last_search_sync = now
    try:
        report = retrieval.sync_if_enabled(budget_seconds=SEARCH_SYNC_BUDGET_SECONDS)
    except ModelUnavailableError as exc:
        _report(search="Unavailable")
        logger.warning("Search data not updated, model unavailable: %s", exc)
        return
    except PyMongoError as exc:
        logger.warning("Search data not updated, MongoDB unavailable: %s", exc)
        return
    if report is None:
        return
    _report(search="Indexing" if report.remaining else "Ready")
    total = _search_progress or retrieval.SyncReport()
    total.indexed += report.indexed
    total.chunks += report.chunks
    total.removed += report.removed
    if report.remaining:
        _search_progress = total
        _last_search_sync = None  # go on next cycle
        logger.info(
            "Search data in progress: %d resources indexed so far, %d left",
            len(total.indexed),
            report.remaining,
        )
        return
    _search_progress = None
    if total.indexed or total.removed:
        logger.info(
            "Search data: %d resources indexed (%d chunks), %d stale chunks removed",
            len(total.indexed),
            total.chunks,
            total.removed,
        )


def _warm_models() -> None:
    """Load spaCy and MiniLM once at start, so the first attempt is not slow."""
    if not get_settings().semantic_model_enabled:
        logger.info("Written-answer feedback is off (SEMANTIC_MODEL_ENABLED=false)")
        return
    try:
        get_nlp()
        get_encoder()
        _report(model="Ready")
        logger.info("Written-answer feedback models loaded")
    except ModelUnavailableError as exc:
        _report(model="Unavailable", search="Unavailable")
        logger.warning("Written-answer feedback models unavailable: %s", exc)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m app.worker")
    parser.add_argument("--once", action="store_true", help="run one cycle and exit")
    parser.add_argument("--interval", type=float, default=2.0, help="seconds between cycles")
    parser.add_argument(
        "--replay-deletions",
        action="store_true",
        help="re-apply every recorded account deletion (after a restore), then exit",
    )
    parser.add_argument(
        "--compact",
        action="store_true",
        help="with --replay-deletions: drop requests whose backups have all expired",
    )
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    if args.replay_deletions:
        sys.exit(_replay_deletions(args.compact))
    prepare_database()
    _report(model="Starting" if get_settings().semantic_model_enabled else "Disabled", search="Preparing" if get_settings().semantic_model_enabled else "Disabled")
    _warm_models()
    if args.once:
        _cycle()
        return
    logger.info("Worker started; polling every %.1f s", args.interval)
    try:
        while True:
            _cycle()
            time.sleep(max(args.interval, 0.2))
    except KeyboardInterrupt:
        logger.info("Worker stopped")


if __name__ == "__main__":
    main()
