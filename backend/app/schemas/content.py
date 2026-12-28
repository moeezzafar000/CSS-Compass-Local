"""Shapes shared by reviewable content (resources, questions, later rubrics)."""

from enum import StrEnum
from typing import Annotated

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ContentStatus(StrEnum):
    DRAFT = "DRAFT"
    PENDING_REVIEW = "PENDING_REVIEW"
    PUBLISHED = "PUBLISHED"
    REJECTED = "REJECTED"
    WITHDRAWN = "WITHDRAWN"


class ContentType(StrEnum):
    RESOURCE = "resource"
    QUESTION = "question"
    RUBRIC = "rubric"
    ARTICLE = "article"


class ReviewDecision(StrEnum):
    SUBMIT = "SUBMIT"
    APPROVE = "APPROVE"
    REJECT = "REJECT"
    WITHDRAW = "WITHDRAW"
    RESTORE = "RESTORE"


class ReviewRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: ReviewDecision
    expected_revision: int = Field(ge=1)
    reason: Reason | None = Field(default=None, validate_default=True)

    @field_validator("reason")
    @classmethod
    def _reason_when_taking_down(cls, reason: str | None, info: ValidationInfo) -> str | None:
        needed = info.data.get("decision") in (
            ReviewDecision.REJECT,
            ReviewDecision.WITHDRAW,
            ReviewDecision.RESTORE,
        )
        if needed and reason is None:
            raise ValueError("required to reject, withdraw or restore")
        return reason


class ReviewResponse(BaseModel):
    id: str
    status: ContentStatus
    revision: int
