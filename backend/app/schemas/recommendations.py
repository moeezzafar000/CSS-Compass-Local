"""M04 API-20 GET /me/recommendations. See docs/modules/M04.md section 3."""

from datetime import UTC, datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import ObjectIdStr, Page
from app.schemas.questions import QuestionType
from app.schemas.resources import ResourceCard


class RecommendationQuery(BaseModel):
    """Query string filters. All optional; unknown parameters are rejected."""

    model_config = ConfigDict(extra="forbid", populate_by_name=True)

    subject_id: ObjectIdStr | None = None
    question_type: QuestionType | None = None
    from_: datetime | None = Field(default=None, alias="from")
    to: datetime | None = None

    @field_validator("from_", "to")
    @classmethod
    def _as_utc(cls, value: datetime | None) -> datetime | None:
        if value is None:
            return None
        if value.tzinfo is None:  # the contract says UTC, so a bare time is UTC
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def _from_before_to(self) -> "RecommendationQuery":
        if self.from_ is not None and self.to is not None and self.from_ >= self.to:
            raise ValueError("from must be before to")
        return self


class Reason(StrEnum):
    WEAK_TOPIC = "WEAK_TOPIC"
    NOT_PRACTISED = "NOT_PRACTISED"
    TYPE_WEAKNESS = "TYPE_WEAKNESS"


class Label(StrEnum):
    NEEDS_PRACTICE = "NEEDS_PRACTICE"
    DEVELOPING = "DEVELOPING"
    STRONG = "STRONG"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


class MethodGroup(StrEnum):
    OBJECTIVE = "OBJECTIVE"  # KEY_MATCH, RULE_CHECK
    REVIEWER = "REVIEWER"  # HUMAN_REVIEW


class RankInputs(BaseModel):
    need: float
    type_match: int
    not_opened: int


class RankedResource(ResourceCard):
    """A ResourceCard plus the formula inputs (FR-021). Both null on a cold start.

    `revision` is the resource's revision when it was ranked. It is kept for the stored
    record (A1.19) and never sent to the client."""

    rank: float | None
    inputs: RankInputs | None
    revision: int | None = Field(default=None, exclude=True)


class EvidenceRef(BaseModel):
    """One marked answer that counted: which attempt, which result revision, which question.
    A reference only: no answer text, no mark (A1.19)."""

    attempt_id: str
    evaluation_revision: int
    question_id: str


class PracticeHint(BaseModel):
    """Body hint for API-14 POST /attempts with mode TOPIC."""

    subject_id: str
    topic_ids: list[str]


class RecommendationItem(BaseModel):
    practice_available: bool | None = None
    topic_id: str
    topic_name: str | None = None  # null only if the topic row has gone
    subject_id: str
    subject_name: str | None = None
    reason: Reason
    label: Label | None
    evidence_count: int
    method: MethodGroup | None
    smoothed_score: float | None  # null when there is no evidence; never a fallback 0
    s_rank: float
    focus_question_type: QuestionType | None
    practice: PracticeHint
    resources: list[RankedResource]
    # The marked answers behind the label, for the stored record (A1.19); never sent.
    evidence: list[EvidenceRef] = Field(default_factory=list, exclude=True)


class ConceptReviewReason(StrEnum):
    CONCEPT_NOT_DETECTED = "CONCEPT_NOT_DETECTED"


class ReviewResource(ResourceCard):
    """A published note linked from the rubric concept. `revision` is kept for the stored record
    and never sent."""

    revision: int | None = Field(default=None, exclude=True)


class ConceptReview(BaseModel):
    """ "Review this concept" (M05 -> M04, decision D40): a key point the checker did not detect
    in the student's latest written answer to a question, with the published notes the rubric
    links to that point. Advisory only: it is never a mark, never counted in s or in the
    resource rank (M04 decision D3), and a point not detected is not a wrong exam answer."""

    reason: ConceptReviewReason
    message: str
    question_id: str
    question_prompt: str | None = None
    subject_id: str
    subject_name: str | None = None
    topic_ids: list[str]
    concept_id: str
    concept_description: str | None = None
    attempt_id: str
    evaluation_revision: int
    answered_at: datetime
    resources: list[ReviewResource]
    no_resource_available: bool


class RecommendationsOut(BaseModel):
    """`snapshot_id` and `recorded_at` name the stored record of this answer (A1.19, FR-064).
    Both are null only when the record could not be stored; the suggestions are still real.

    `concept_reviews` is a separate advisory list ("Review this concept", D40). It does not
    change `items`, the rule or `cold_start`."""

    rule_version: str
    cold_start: bool
    message: str
    items: list[RecommendationItem]
    concept_reviews: list[ConceptReview] = Field(default_factory=list)
    snapshot_id: str | None = None
    recorded_at: datetime | None = None


class NextActionState(StrEnum):
    RESOURCE = "RESOURCE"  # a published resource to study, with practice for the topic
    NO_RESOURCE = "NO_RESOURCE"  # a topic to work on, but no published resource for it yet
    NONE = "NONE"  # nothing to suggest (no syllabus topics, or strong everywhere)


class NextActionOut(BaseModel):
    """M12 FR-070: the single next step, with the data behind it (an M04 recommendation item).

    `item.resources` is empty exactly when `state` is NO_RESOURCE; `alternative` is then the first
    API-20 recommendation (a topic that has material), so the student is not left empty-handed.
    `practice_questions` is how many published questions the practice link would draw from, so a
    student is never sent to an empty practice set without being told.
    """

    state: NextActionState
    message: str
    rule_version: str
    cold_start: bool
    item: RecommendationItem | None
    # NO_RESOURCE only: the first recommendation that does have material, if there is one.
    alternative: RecommendationItem | None = None
    practice_questions: int


# ---- A1.19: the stored record of a recommendation (FR-064) --------------------------------


class RecordScope(BaseModel):
    """The filters of the request the record answers. All null for the default view."""

    model_config = ConfigDict(populate_by_name=True)

    subject_id: str | None = None
    question_type: QuestionType | None = None
    from_: datetime | None = Field(default=None, alias="from")
    to: datetime | None = None


class RecordedResource(BaseModel):
    """A resource as it was ranked. A resource withdrawn since (or no longer published) has
    `available` false and no title: its link stays suppressed. `revision` is the resource's
    revision at that time; `changed` is true when it has been edited since."""

    resource_id: str
    type: str
    revision: int | None
    rank: float | None
    inputs: RankInputs | None
    available: bool
    title: str | None
    changed: bool


class RecordedItem(BaseModel):
    """One suggestion as it was explained then. The numbers are the stored ones, not a new
    calculation. Topic and subject names are read now (the catalogue's current names)."""

    position: int
    topic_id: str
    topic_name: str | None
    subject_id: str
    subject_name: str | None
    reason: Reason
    label: Label | None
    method: MethodGroup | None
    evidence_count: int
    smoothed_score: float | None
    s_rank: float
    focus_question_type: QuestionType | None
    practice: PracticeHint
    evidence: list[EvidenceRef]
    resources: list[RecordedResource]


class RecordedConceptReview(BaseModel):
    """A "Review this concept" suggestion as it was made (D40). The concept description is the
    stored one; resources are checked live as for topic suggestions (rank and inputs null)."""

    position: int
    reason: ConceptReviewReason
    question_id: str
    subject_id: str
    subject_name: str | None
    concept_id: str
    concept_description: str | None
    attempt_id: str
    evaluation_revision: int
    resources: list[RecordedResource]


class RecommendationRecord(BaseModel):
    """GET /me/recommendations/records/{id}: why a recommendation was made, as it was made."""

    id: str
    created_at: datetime
    rule_version: str
    schema_version: int
    cold_start: bool
    message: str
    scope: RecordScope
    items: list[RecordedItem]
    concept_reviews: list[RecordedConceptReview] = Field(default_factory=list)


class RecordSummary(BaseModel):
    id: str
    created_at: datetime
    rule_version: str
    cold_start: bool
    message: str
    scope: RecordScope
    suggestions: int


RecordPage = Page[RecordSummary]
