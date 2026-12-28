"""M03 practice and quiz: API-14 to API-17 and API-40 (docs/modules/M03.md).

Student-facing models never carry an answer key or rubric: those stay in the stored
snapshots, which only the server (M09 marking) reads.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.schemas.common import ObjectIdStr, TopicIds
from app.schemas.mock_papers import PaperLayout
from app.schemas.questions import Option, QuestionType

MAX_QUESTIONS = 100
# Characters, not words: 3,000 essay words fit well inside this. Word limits are checked
# separately against each question's word_limit.
MAX_ANSWER_CHARS = 30_000


class AttemptMode(StrEnum):
    TOPIC = "TOPIC"
    QUESTION_BANK = "QUESTION_BANK"
    MOCK_PAPER = "MOCK_PAPER"


class AttemptStatus(StrEnum):
    IN_PROGRESS = "IN_PROGRESS"
    SUBMITTED = "SUBMITTED"
    EVALUATING = "EVALUATING"
    COMPLETED = "COMPLETED"
    COMPLETED_PARTIAL = "COMPLETED_PARTIAL"
    EVALUATION_FAILED = "EVALUATION_FAILED"


class SubmissionReason(StrEnum):
    MANUAL = "MANUAL"
    DEADLINE = "DEADLINE"


class AttemptStart(BaseModel):
    """API-14 request.

    TOPIC needs `topic_ids`. With `question_ids` (stable question ids, not version ids) the
    attempt holds exactly those questions in that order; otherwise the server picks
    `question_count` published questions at random from the subject (and topics).
    `question_count` is an addition to the contracts doc: without it there is no way to
    ask for a short practice set.
    """

    model_config = ConfigDict(extra="forbid")

    mode: AttemptMode
    subject_id: ObjectIdStr
    topic_ids: TopicIds | None = None
    question_ids: list[ObjectIdStr] | None = Field(default=None, min_length=1)
    question_count: int = Field(default=10, ge=1, le=MAX_QUESTIONS)
    timed: bool = False

    @field_validator("question_ids")
    @classmethod
    def _unique_questions(cls, values: list[str] | None) -> list[str] | None:
        if values is not None and len(set(values)) != len(values):
            raise ValueError("must not repeat")
        return values

    @model_validator(mode="after")
    def _mode_rules(self) -> "AttemptStart":
        if self.mode is AttemptMode.TOPIC and not self.topic_ids:
            raise ValueError("TOPIC practice needs topic_ids")
        if self.mode is AttemptMode.MOCK_PAPER and not self.timed:
            raise ValueError("a mock paper is always timed")
        return self


class AttemptQuestion(BaseModel):
    """One question as the student sees it. No key, no rubric."""

    question_id: str
    version: int
    type: QuestionType
    prompt: str
    options: list[Option] | None = None
    max_mark: float
    # The limit the server enforces on a written answer (the question's own limit, never above
    # the pilot maximum for its type), or null when there is none.
    word_limit: int | None = None
    # AUTOMATIC | FEEDBACK_ONLY | REVIEWER | UNMARKED: how this question will be assessed
    # (SRS 4.9.2). UNMARKED is past-paper writing practice (D60).
    marking_mode: str
    # A numeric short question (D52): the answer must be one number, checked on save.
    numeric: bool = False


class SavedResponse(BaseModel):
    question_id: str
    answer_text: str | None = None
    selected_option_id: str | None = None
    saved_at: datetime


class AttemptStarted(BaseModel):
    """API-14 201 body. `subject_id`, `topic_ids`, `started_at` and `time_limit_minutes`
    are additions to the contracts doc that the quiz screen needs. `paper` (T5) is the
    FPSC layout of a MOCK_PAPER attempt and null for every other mode."""

    id: str
    mode: AttemptMode
    subject_id: str
    topic_ids: list[str]
    status: AttemptStatus
    started_at: datetime
    deadline: datetime | None
    time_limit_minutes: int | None
    revision: int
    questions: list[AttemptQuestion]
    paper: PaperLayout | None = None


class AttemptDetail(AttemptStarted):
    """API-15: the API-14 body plus saved answers and the server clock.

    `responses` lists only answered questions. The timer counts down from
    `deadline - server_time`, never from the browser clock.
    """

    responses: list[SavedResponse]
    server_time: datetime
    submitted_at: datetime | None = None
    submission_reason: SubmissionReason | None = None


class ResponseSave(BaseModel):
    """API-16 request. Send exactly one of `answer_text` (written types) or
    `selected_option_id` (MCQ). An empty `answer_text` or a null `selected_option_id`
    clears the answer."""

    model_config = ConfigDict(extra="forbid")

    answer_text: str | None = Field(default=None, max_length=MAX_ANSWER_CHARS)
    selected_option_id: str | None = Field(default=None, max_length=20)
    expected_revision: int = Field(ge=0)

    @model_validator(mode="after")
    def _exactly_one_answer(self) -> "ResponseSave":
        sent = {"answer_text", "selected_option_id"} & self.model_fields_set
        if len(sent) != 1:
            raise ValueError("send exactly one of answer_text or selected_option_id")
        return self


class ResponseSaved(BaseModel):
    attempt_id: str
    question_id: str
    revision: int
    saved: bool = True
    saved_at: datetime


class AttemptSubmitted(BaseModel):
    """API-17 202 body. A repeat call returns the current status."""

    attempt_id: str
    status: AttemptStatus
    submission_reason: SubmissionReason | None


class AttemptHistoryQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    mode: AttemptMode | None = None
    status: AttemptStatus | None = None
    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=20, ge=1, le=50)


class AttemptSummary(BaseModel):
    """API-40 item. `mode` and `status` are plain strings so older seed rows still list.

    `overall_mark` is null until M09 has marked the attempt; it is never a stand-in 0.
    """

    id: str
    mode: str
    subject_id: str
    status: str
    started_at: datetime | None
    submitted_at: datetime | None = None
    deadline: datetime | None = None
    question_count: int
    overall_mark: float | None
    max_mark: float
