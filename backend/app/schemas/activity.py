"""API-41 (M01): a student opened or downloaded a published resource."""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict


class ActivityEventType(StrEnum):
    OPENED = "OPENED"
    DOWNLOADED = "DOWNLOADED"


class ActivityCreate(BaseModel):
    """The client names the resource and the event. The server sets user_id and `at`."""

    model_config = ConfigDict(extra="forbid")

    resource_id: str
    event: ActivityEventType


class ActivityOut(BaseModel):
    id: str
    resource_id: str
    event: ActivityEventType
    at: datetime
