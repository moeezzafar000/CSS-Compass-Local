"""API-53: is each dependency ready? Never raises; a failing part is reported as "down"."""

import importlib.util
import logging

from pymongo.errors import PyMongoError

from app.config import get_settings
from app.repositories import worker_state
from app.schemas.health import ReadyResponse
from app.services.clock import utc_now

logger = logging.getLogger(__name__)


def _semantic_model() -> str:
    if not get_settings().semantic_model_enabled:
        return "disabled"
    return "ok" if importlib.util.find_spec("sentence_transformers") else "down"


def check() -> ReadyResponse:
    try:
        version = worker_state.mongodb_version()
        heartbeat = worker_state.find_heartbeat()
        mongodb = "ok"
    except PyMongoError as exc:
        logger.warning("Readiness: MongoDB is down: %s", exc)
        version, heartbeat, mongodb = None, None, "down"
    return ReadyResponse(
        mongodb=mongodb,
        mongodb_version=version,
        semantic_model=_semantic_model(),
        worker_heartbeat_at=heartbeat,
    )


def is_ready(report: ReadyResponse) -> bool:
    return report.mongodb == "ok" and report.semantic_model != "down"


def record_worker_heartbeat() -> None:
    """For the background worker (M03/M07 loop) to call once per polling cycle."""
    worker_state.record_heartbeat(utc_now())
