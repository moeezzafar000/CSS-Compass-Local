"""API-53 response."""

from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class ReadyResponse(BaseModel):
    mongodb: Literal["ok", "down"]
    mongodb_version: str | None = None
    semantic_model: Literal["ok", "disabled", "down"]
    worker_heartbeat_at: datetime | None = None
