from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
Subject = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]


class Role(StrEnum):
    STUDENT = "STUDENT"
    ADMIN = "ADMIN"


class UserStatus(StrEnum):
    ACTIVE = "ACTIVE"
    INACTIVE = "INACTIVE"
    PENDING_DELETION = "PENDING_DELETION"


class SafeUser(BaseModel):
    """A user as clients may see it. Never carries the password hash."""

    id: str
    email: str
    name: str
    role: Role
    status: UserStatus
    reviewer_capability: bool
    created_at: datetime


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid")

    target_exam_year: int | None = Field(default=None, ge=2000, le=2100)
    optional_subjects: list[Subject] = Field(default_factory=list, max_length=20)


class MeResponse(SafeUser):
    preferences: Preferences


class MeUpdate(BaseModel):
    """PATCH /me. A supplied `preferences` object replaces the stored one."""

    model_config = ConfigDict(extra="forbid")

    name: Name | None = None
    preferences: Preferences | None = None

    @field_validator("name", "preferences", mode="before")
    @classmethod
    def _no_explicit_null(cls, value: object) -> object:
        # Omit a field to leave it unchanged; null is not a way to clear it.
        if value is None:
            raise ValueError("must not be null")
        return value


class DeleteAccountRequest(BaseModel):
    """DELETE /me."""

    model_config = ConfigDict(extra="forbid")

    password: str = Field(min_length=1, max_length=128)
    confirm: Literal["DELETE"]


class DeletionState(StrEnum):
    REQUESTED = "REQUESTED"
    DONE = "DONE"


class DeletionRequestResponse(BaseModel):
    deletion_request_id: str
    state: DeletionState
    complete_by: datetime
