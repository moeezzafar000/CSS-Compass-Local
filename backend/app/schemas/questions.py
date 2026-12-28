"""API-29. The shape of a question, and of its key, depends on `type`."""

import re
from datetime import datetime
from decimal import Decimal
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    SerializerFunctionWrapHandler,
    StringConstraints,
    ValidationInfo,
    field_validator,
    model_serializer,
    model_validator,
)

from app.schemas.common import ObjectIdStr, TopicIds
from app.schemas.content import ContentStatus

Prompt = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20_000)]
OptionId = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
OptionText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]
Answer = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
ModelAnswer = Annotated[str, StringConstraints(min_length=1, max_length=20_000)]
# A1.14: why the right option is right. Plain text; empty or blank is refused, not stored.
Explanation = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)
]

WORD_CAPS = {"ESSAY": 3000, "PRECIS": 500}
# The same year bounds as a past-paper resource (schemas/resources.py).
PAPER_YEAR_MIN, PAPER_YEAR_MAX = 1950, 2100
PAPER_QUESTION_MAX = 99


class QuestionType(StrEnum):
    MCQ = "MCQ"
    SHORT = "SHORT"
    DESCRIPTIVE = "DESCRIPTIVE"
    ANALYTICAL = "ANALYTICAL"
    COMPREHENSION = "COMPREHENSION"
    ESSAY = "ESSAY"
    PRECIS = "PRECIS"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Option(_Strict):
    id: OptionId
    text: OptionText


class McqKey(_Strict):
    option_id: OptionId
    # A1.14: optional. Part of the key, so it is frozen into an attempt's snapshot and is shown
    # only where the key is shown: the marked results (API-18), never while the attempt is open.
    explanation: Explanation | None = None

    @model_serializer(mode="wrap")
    def _omit_missing_explanation(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # Stored only when written, so an earlier question keeps its exact shape everywhere.
        data = handler(self)
        if data.get("explanation") is None:
            data.pop("explanation", None)
        return data


# One plain number, as the rule check reads it: "3.1416", "-0.5", "1,947".
_SINGLE_NUMBER = re.compile(r"-?\d+(?:[.,]\d+)*")


def single_number(text: str) -> Decimal | None:
    """The value of an accepted answer that is one plain number, else None."""
    text = text.strip()
    return Decimal(text.replace(",", "")) if _SINGLE_NUMBER.fullmatch(text) else None


class ShortKey(_Strict):
    accepted_answers: list[Answer] = Field(min_length=1, max_length=10)
    # FR-049 / Algorithm 5.7 step 03: an absolute tolerance for a numeric answer, declared by
    # the question author. Absent means numbers compare exactly (rule short-r2 behaviour).
    tolerance: float | None = Field(default=None, gt=0, allow_inf_nan=False, strict=True)

    @model_validator(mode="after")
    def _tolerance_fits_the_numbers(self) -> "ShortKey":
        if self.tolerance is None:
            return self
        numbers = [n for n in map(single_number, self.accepted_answers) if n is not None]
        if not numbers:
            raise ValueError("tolerance needs at least one accepted answer that is a single number")
        nonzero = [abs(n) for n in numbers if n != 0]
        if nonzero and Decimal(str(self.tolerance)) >= min(nonzero):
            raise ValueError(
                f"tolerance must be smaller than {min(nonzero)}, or 0 would count as correct"
            )
        return self

    @model_serializer(mode="wrap")
    def _omit_undeclared_tolerance(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        # Stored only when declared, so an exact key keeps its earlier shape everywhere.
        data = handler(self)
        if data.get("tolerance") is None:
            data.pop("tolerance", None)
        return data


class RubricKey(_Strict):
    model_answer: ModelAnswer | None = None


class PastPaper(_Strict):
    """M06 FR-031: where a question came from. Whole numbers only, so "2021" is refused."""

    year: Annotated[int, Field(strict=True, ge=PAPER_YEAR_MIN, le=PAPER_YEAR_MAX)]
    question_no: Annotated[int, Field(strict=True, ge=1, le=PAPER_QUESTION_MAX)]


class PastPaperOut(BaseModel):
    """What is stored, read leniently: older imports were not checked, so a number may be absent."""

    year: int
    question_no: int | None = None


class BasedOn(_Strict):
    """M03 writing practice: the paper a project-written practice question is based on.

    Not a `past_paper` block: the topic statistics count only real past-paper records, so a
    practice question written from one never counts a second time.
    """

    subject_code: Annotated[str, StringConstraints(min_length=1, max_length=20)]
    year: Annotated[int, Field(strict=True, ge=PAPER_YEAR_MIN, le=PAPER_YEAR_MAX)]
    question_no: Annotated[int, Field(strict=True, ge=1, le=PAPER_QUESTION_MAX)]
    paper_kind: Literal["FPSC", "THIRD_PARTY"]
    paper_url: Annotated[str, StringConstraints(pattern=r"^https://\S+$", max_length=2000)]
    wording_by: Literal["CLAUDE"]
    expert_checked: Literal[False]


class _QuestionBase(_Strict):
    prompt: Prompt
    subject_id: ObjectIdStr
    topic_ids: TopicIds
    source_id: ObjectIdStr
    max_mark: float = Field(gt=0, le=100, allow_inf_nan=False)
    # Optional: only questions taken from an examination paper carry it.
    past_paper: PastPaper | None = None


class McqQuestion(_QuestionBase):
    type: Literal["MCQ"]
    options: list[Option] = Field(min_length=2, max_length=6)
    key: McqKey

    @field_validator("options")
    @classmethod
    def _unique_option_ids(cls, options: list[Option]) -> list[Option]:
        if len({o.id for o in options}) != len(options):
            raise ValueError("option ids must not repeat")
        return options

    @field_validator("key")
    @classmethod
    def _key_names_an_option(cls, key: McqKey, info: ValidationInfo) -> McqKey:
        options = info.data.get("options")
        if options is not None and key.option_id not in {o.id for o in options}:
            raise ValueError("key must name one of the options")
        return key


class ShortQuestion(_QuestionBase):
    type: Literal["SHORT"]
    key: ShortKey
    word_limit: int | None = Field(default=None, ge=1, le=3000)


class RubricQuestion(_QuestionBase):
    type: Literal["DESCRIPTIVE", "ANALYTICAL", "COMPREHENSION", "ESSAY", "PRECIS"]
    key: RubricKey
    # Format check only: M05 owns rubric_versions.
    rubric_version_id: ObjectIdStr
    word_limit: int | None = Field(default=None, ge=1, le=3000, validate_default=True)

    @field_validator("word_limit")
    @classmethod
    def _essay_and_precis_caps(cls, limit: int | None, info: ValidationInfo) -> int | None:
        cap = WORD_CAPS.get(info.data.get("type", ""))
        if cap is not None and (limit is None or limit > cap):
            raise ValueError(f"required, at most {cap}")
        return limit


class PracticeQuestion(_QuestionBase):
    """Unmarked writing practice (decision D60). Loaded from a reviewed content batch only: the
    admin create and edit routes use `QuestionCreate`, which has no such question. It has no
    rubric and no key, so nothing can mark it; the result says so."""

    type: Literal["DESCRIPTIVE"]
    practice_only: Literal[True]
    based_on: BasedOn
    key: dict[str, Any] = Field(default_factory=dict, max_length=0)
    word_limit: int | None = Field(default=None, ge=1, le=3000)

    @field_validator("past_paper")
    @classmethod
    def _no_past_paper_block(cls, value: PastPaper | None) -> None:
        if value is not None:
            raise ValueError("a practice question is not a past-paper record")


QuestionCreate = Annotated[
    McqQuestion | ShortQuestion | RubricQuestion, Field(discriminator="type")
]


class QuestionCreated(BaseModel):
    id: str
    question_id: str
    version: int
    status: ContentStatus


class QuestionSummary(BaseModel):
    """API-44. No key."""

    id: str
    question_id: str
    version: int
    type: QuestionType
    status: ContentStatus
    prompt_preview: str
    updated_at: datetime | None = None
    past_paper: PastPaperOut | None = None


class QuestionDetail(BaseModel):
    """API-45. Includes the key: admin routes only."""

    id: str
    question_id: str
    version: int
    type: QuestionType
    prompt: str
    subject_id: str
    topic_ids: list[str]
    options: list[Option] | None = None
    key: dict[str, Any]
    rubric_version_id: str | None = None
    max_mark: float
    word_limit: int | None = None
    assessment_mode: str
    source_id: str
    generated: bool
    generator: str | None = None  # M06: "TEMPLATE" for a template draft
    past_paper: PastPaperOut | None = None
    practice_only: bool | None = None
    based_on: dict[str, Any] | None = None
    status: ContentStatus
    revision: int
    created_at: datetime | None = None
    updated_at: datetime | None = None


class QuestionUpdate(_Strict):
    """API-46. Send only what changes. `type` cannot change.

    Values are loosely typed here on purpose: the service merges them over the stored
    question and validates the result with `QuestionCreate`, so the rules live once.
    """

    expected_revision: int = Field(ge=1)
    prompt: Any = None
    subject_id: Any = None
    topic_ids: Any = None
    options: Any = None
    key: Any = None
    rubric_version_id: Any = None
    max_mark: Any = None
    word_limit: Any = None
    source_id: Any = None
    # Replaces the whole block. Leaving it out keeps the stored one; null is refused.
    past_paper: Any = None


class QuestionRevised(BaseModel):
    id: str
    version: int
    status: ContentStatus
