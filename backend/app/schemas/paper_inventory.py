"""M06 paper inventory (FR-031, D53): what is known about each exam paper of a subject.

One record per subject and year. RECORDED says the paper is held and, optionally, how many
questions the real paper had; UNAVAILABLE says it could not be obtained, and why. The trends
page uses these to show inventory completeness instead of guessing it.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, model_validator

MIN_YEAR, MAX_YEAR = 1950, 2100  # the same range as a past-paper question's year


class PaperStatus(StrEnum):
    RECORDED = "RECORDED"
    UNAVAILABLE = "UNAVAILABLE"


class PaperRecordIn(BaseModel):
    """PUT body. A missing paper needs a reason; a question count is for a held paper only."""

    model_config = ConfigDict(extra="forbid")

    status: PaperStatus
    expected_questions: int | None = Field(default=None, ge=1, le=99, strict=True)
    reason: str | None = Field(default=None, max_length=300)

    @model_validator(mode="after")
    def _fits_status(self) -> "PaperRecordIn":
        self.reason = (self.reason or "").strip() or None
        if self.status is PaperStatus.UNAVAILABLE:
            if self.reason is None:
                raise ValueError("an unavailable paper needs a reason")
            if self.expected_questions is not None:
                raise ValueError("an unavailable paper has no question count")
        return self


class PaperRecordOut(BaseModel):
    subject_id: str
    year: int
    status: PaperStatus
    expected_questions: int | None = None
    reason: str | None = None
    updated_at: datetime
