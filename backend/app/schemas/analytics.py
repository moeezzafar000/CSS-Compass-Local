"""M12 API-21 GET /me/analytics and API-38 GET /admin/analytics. See docs/modules/M12.md."""

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from app.schemas.common import ObjectIdStr
from app.schemas.content import ContentStatus
from app.schemas.questions import QuestionType
from app.schemas.recommendations import Label, MethodGroup

MAX_RANGE_DAYS = 366


class DateRangeQuery(BaseModel):
    """Inclusive ISO dates (Asia/Karachi days). Unknown parameters are rejected."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    from_: date | None = Field(default=None, alias="from", ge=date(2000, 1, 1), le=date(2100, 1, 1))
    to: date | None = Field(default=None, ge=date(2000, 1, 1), le=date(2100, 1, 1))

    @field_validator("to")
    @classmethod
    def _range(cls, to: date | None, info: ValidationInfo) -> date | None:
        from_ = info.data.get("from_")
        if to is not None and from_ is not None:
            if from_ > to:
                raise ValueError("from must not be after to")
            if (to - from_).days > MAX_RANGE_DAYS:
                raise ValueError(f"the range may be at most {MAX_RANGE_DAYS} days")
        return to


class AdminAnalyticsQuery(DateRangeQuery):
    """API-38 filters."""


class MyAnalyticsQuery(DateRangeQuery):
    """API-21 filters."""

    subject_id: ObjectIdStr | None = None
    question_type: QuestionType | None = None


class MethodFamily(StrEnum):
    OBJECTIVE = "OBJECTIVE"
    REVIEWER = "REVIEWER"
    SEMANTIC = "SEMANTIC"
    PROMPT = "PROMPT"


class ObjectiveTotals(BaseModel):
    attempted: int
    correct: int
    pct: float | None
    scale: str = "0-100 % of marks"


class SemanticTotals(BaseModel):
    evaluated: int
    mean_coverage: float | None
    scale: str = "0-1 advisory coverage index"


class ReviewerTotals(BaseModel):
    reviewed: int
    pending: int
    mean_pct: float | None
    scale: str = "0-100 % of marks"


class WritingTotals(BaseModel):
    count: int
    earned: float
    possible: float
    pct: float | None


class ByMethod(BaseModel):
    """Marks and estimates are weighted separately within each method."""

    guided: WritingTotals
    prompt: WritingTotals

    objective: ObjectiveTotals
    semantic: SemanticTotals
    reviewer: ReviewerTotals


class TopicRow(BaseModel):
    topic_id: str
    name: str
    attempts: int  # scored answers, repeats included
    distinct_questions: int  # questions used by the rule: latest mark each, at most 5
    pct: float | None  # plain mean of those marks; the label uses the smoothed score
    label: Label
    method: MethodGroup


class TypeRow(BaseModel):
    question_type: QuestionType
    method_family: MethodFamily
    attempts: int
    scored: int
    awaiting_review: int
    pct: float | None


class TrendPoint(BaseModel):
    week: date  # the Monday of an Asia/Karachi week
    method_family: MethodFamily
    n: int
    pct: float
    config_note: str | None


class SubjectMarks(BaseModel):
    subject_id: str
    by_method: ByMethod


class MyAnalyticsOut(BaseModel):
    attempts: int
    answers: int
    by_subject: list[SubjectMarks]
    by_method: ByMethod
    by_topic: list[TopicRow]
    by_type: list[TypeRow]
    over_time: list[TrendPoint]
    empty: bool  # true only when the student has no marked history at all
    generated_at: datetime


class DateRange(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    from_: date | None = Field(alias="from", serialization_alias="from")
    to: date | None


class ResourceOpens(BaseModel):
    OPENED: int = 0
    DOWNLOADED: int = 0


class TopResource(BaseModel):
    resource_id: str
    title: str
    opens: int


class AdminAnalyticsOut(BaseModel):
    """Aggregate counts only: no answers, no marks, no user ids or emails (FR-058)."""

    active_users: int
    attempts_started: int
    attempts_submitted: int
    evaluations_failed: int
    content_by_status: dict[ContentStatus, int]
    resource_opens: ResourceOpens
    top_resources: list[TopResource]
    range: DateRange
    generated_at: datetime
