"""API-18 GET /attempts/{id}/results (M09). docs/modules/M09.md.

`mark` and `overall_mark` are null whenever no real mark exists; `item_status` says why.
The answer key and reference answer appear only here, and only once the attempt is marked.
`item_status`, `prompt`, `options`, the student's own answer and the key fields are
additions to the contracts doc's ResultItem; `method`, `item_status` and `index_status` are
plain strings so older seed rows still read.
"""

from datetime import datetime

from pydantic import BaseModel

from app.schemas.attempts import AttemptStatus
from app.schemas.questions import Option, QuestionType


class ResourceLink(BaseModel):
    """A PUBLISHED study resource (FR-030); the screen links to /study/materials/{id}."""

    id: str
    title: str | None = None
    type: str | None = None


class ConceptResult(BaseModel):
    """M05 concept status. `start`/`end` index the exact passage of `answer_text` that
    supports it; null for not_detected / not_assessed. Similarity scores are not sent."""

    id: str
    status: str  # detected | uncertain | not_detected | not_assessed
    start: int | None = None
    end: int | None = None
    description: str | None = None
    warning_start: int | None = None
    warning_end: int | None = None
    caution: bool = False  # a negation or caution rule made it uncertain
    resource_links: list[ResourceLink] = []


class Gap(BaseModel):
    concept_id: str
    description: str
    status: str
    message: str
    resource_links: list[ResourceLink] = []
    no_resource_available: bool = False


class Reason(BaseModel):
    code: str
    detail: str


class AssessmentInfo(BaseModel):
    """ "How this was assessed": the M05 status, why it abstained, and the versions used."""

    evaluation_status: str | None = None  # EVALUATED | ABSTAINED | UNSUPPORTED_INPUT
    reasons: list[Reason] = []
    guidance: str | None = None
    versions: dict | None = None


class WritingCheckRow(BaseModel):
    id: str
    label: str
    value: str
    status: str  # ok | advise | info
    detail: str


class WritingCheck(BaseModel):
    """Advisory counts and layout checks on a written answer. Never a mark (FR-051)."""

    version: str
    kind: str  # ESSAY | PRECIS | ANSWER
    word_count: int
    word_limit: int | None = None
    checks: list[WritingCheckRow] = []
    outline: list[str] = []
    method: str = ""


class ResultItem(BaseModel):
    question_id: str
    type: QuestionType
    method: str  # KEY_MATCH | RULE_CHECK | SEMANTIC_FEEDBACK | HUMAN_REVIEW
    # MARKED | NEEDS_REVIEW | NOT_ANSWERED | NOT_AUTO_GRADED | FEEDBACK_READY
    # | GUIDANCE_ONLY | FEEDBACK_UNAVAILABLE | FEEDBACK_PENDING (older results) | ERROR
    item_status: str | None = None
    mark: float | None
    max_mark: float
    coverage_index: float | None = None
    rubric_version: str | None = None
    # NOT_APPLICABLE | VALIDATION_PENDING | RELEASED | ABSTAINED | NOT_SUPPORTED
    index_status: str
    concepts: list[ConceptResult] = []
    gaps: list[Gap] = []
    feedback: list[str] = []
    resource_links: list[ResourceLink] = []
    assessment: AssessmentInfo | None = None
    writing_check: WritingCheck | None = None
    # From the frozen snapshot and the saved response (read time, not stored twice).
    prompt: str | None = None
    options: list[Option] | None = None
    selected_option_id: str | None = None
    answer_text: str | None = None
    correct_option_id: str | None = None
    # MCQ only, and only when the author wrote one (A1.14). Null means none was written.
    explanation: str | None = None
    accepted_answers: list[str] | None = None
    tolerance: float | None = None  # SHORT: the declared numeric tolerance, null if exact
    model_answer: str | None = None


class AttemptResults(BaseModel):
    """While not marked, `items` is [] and `overall_mark` null. `overall_mark` stays null
    on COMPLETED_PARTIAL: no total until every mark exists (FR-016)."""

    attempt_id: str
    status: AttemptStatus
    evaluation_revision: int
    items: list[ResultItem]
    overall_mark: float | None
    max_mark: float
    message: str
    submitted_at: datetime | None = None
    evaluated_at: datetime | None = None
