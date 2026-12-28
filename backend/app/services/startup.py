import logging

from pymongo.errors import ConnectionFailure, PyMongoError

from app.db import indexes
from app.repositories.deletion_ledger_copy import LedgerCopyDamagedError
from app.services import account_deletion_service

logger = logging.getLogger(__name__)


def prepare_database(replay: bool = True) -> None:
    """Create indexes at start-up, then re-apply recorded account deletions (BR-13: before a
    restored system is used). If MongoDB is down the API still starts; inserts retry, and the
    worker's next start replays. After a restore, run `python -m app.worker --replay-deletions`
    and check it succeeds before opening the app to students."""
    try:
        indexes.ensure_all()
    except ConnectionFailure as exc:
        logger.warning("MongoDB unavailable at start-up, indexes not created yet: %s", exc)
        return
    if not replay:
        return
    try:
        account_deletion_service.replay_from_copy()
    except (PyMongoError, OSError, LedgerCopyDamagedError) as exc:
        logger.error("Deletion replay at start-up failed, run it by hand: %s", exc)
