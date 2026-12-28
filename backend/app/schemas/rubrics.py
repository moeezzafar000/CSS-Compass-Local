"""API-30, API-47 to API-49: rubric versions (M05). The contract M03, M09 and M10 read.

A rubric version holds two separate things (SRS 4.9, Appendix I):

- `concepts`: what the semantic evaluator looks for in a written answer. Each concept has
  aliases (phrasings to match), a positive weight and optional caution rules. Only the
  pilot subjects (Pakistan Affairs, Current Affairs) get concepts.
- `human_criteria`: the 0..max scale a human reviewer applies, with an anchor text for
  every score. Essay and précis rubrics have only these: they are never machine-graded.

Published versions never change. A revision is a new version (API-49), and questions point
at one exact version through `rubric_version_id`.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

from app.schemas.common import ObjectIdStr
from app.schemas.content import ContentStatus

ItemId = Annotated[str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Za-z0-9_-]{1,20}$")]
Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Description = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Alias = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Phrase = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
Anchor = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
ModelAnswer = Annotated[str, StringConstraints(min_length=1, max_length=20_000)]

# Subject codes in the M05 pilot (SRS scope): only these get concept rubrics.
SEMANTIC_SUBJECT_CODES = frozenset({"PA", "CA"})
CONCEPTS_PER_RUBRIC = (4, 8)  # SRS Table 131: 4 to 8 concepts per prompt


class RubricType(StrEnum):
    """The question types that are assessed with a rubric (the same names as questions)."""

    DESCRIPTIVE = "DESCRIPTIVE"
    ANALYTICAL = "ANALYTICAL"
    COMPREHENSION = "COMPREHENSION"
    ESSAY = "ESSAY"
    PRECIS = "PRECIS"


# Types the semantic evaluator runs on. Essay and précis only get human criteria.
SEMANTIC_TYPES = frozenset(
    {RubricType.DESCRIPTIVE, RubricType.ANALYTICAL, RubricType.COMPREHENSION}
)


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


def _unique_ids(items: list[Any], what: str) -> list[Any]:
    if len({item.id for item in items}) != len(items):
        raise ValueError(f"{what} ids must not repeat")
    return items


class CautionKind(StrEnum):
    NUMERIC_VARIANT = "NUMERIC_VARIANT"  # a known wrong date or number
    NEGATION = "NEGATION"  # a negated form of the expected point


class CautionRule(_Strict):
    """SRS 4.9: a case-insensitive whole phrase. Matching it in the evidence window makes
    the concept `uncertain` and records this rule id. It is not a general fact checker."""

    id: ItemId
    kind: CautionKind
    phrase: Phrase


class Concept(_Strict):
    id: ItemId
    description: Description  # the expected point, shown to students as feedback
    aliases: list[Alias] = Field(min_length=1, max_length=10)
    weight: float = Field(gt=0, le=100, allow_inf_nan=False)
    # Approved study resources linked from "not detected" feedback. Format check only.
    resource_ids: list[ObjectIdStr] = Field(default_factory=list, max_length=5)
    caution_rules: list[CautionRule] = Field(default_factory=list, max_length=10)

    @field_validator("aliases")
    @classmethod
    def _distinct_aliases(cls, aliases: list[str]) -> list[str]:
        if len({a.casefold() for a in aliases}) != len(aliases):
            raise ValueError("aliases must not repeat")
        return aliases

    @field_validator("resource_ids")
    @classmethod
    def _distinct_resources(cls, ids: list[str]) -> list[str]:
        if len(set(ids)) != len(ids):
            raise ValueError("must not repeat")
        return ids

    @field_validator("caution_rules")
    @classmethod
    def _distinct_rules(cls, rules: list[CautionRule]) -> list[CautionRule]:
        return _unique_ids(rules, "caution rule")


class HumanCriterion(_Strict):
    """One reviewer criterion. `anchors` has a text for every score from 0 to `max`."""

    id: ItemId
    name: Title
    max: int = Field(ge=1, le=10)
    anchors: dict[str, Anchor]

    @field_validator("anchors")
    @classmethod
    def _one_anchor_per_score(cls, anchors: dict[str, str], info: ValidationInfo) -> dict:
        top = info.data.get("max")
        if top is not None and set(anchors) != {str(score) for score in range(top + 1)}:
            raise ValueError(f"needs exactly one anchor for each score 0 to {top}")
        return anchors


class RubricCreate(_Strict):
    """API-30 request body. Field order matters: later checks read `question_type`."""

    question_type: RubricType
    title: Title
    subject_id: ObjectIdStr
    model_answer: ModelAnswer | None = Field(default=None, validate_default=True)
    concepts: list[Concept] = Field(
        default_factory=list, max_length=CONCEPTS_PER_RUBRIC[1], validate_default=True
    )
    human_criteria: list[HumanCriterion] = Field(
        default_factory=list, max_length=8, validate_default=True
    )
    # Where the expected points come from. Format check only, like questions.
    source_refs: list[ObjectIdStr] = Field(min_length=1, max_length=10)

    @field_validator("model_answer")
    @classmethod
    def _model_answer_when_semantic(cls, answer: str | None, info: ValidationInfo) -> str | None:
        if answer is None and info.data.get("question_type") in SEMANTIC_TYPES:
            raise ValueError("required for this question type")
        return answer

    @field_validator("concepts")
    @classmethod
    def _concepts_for_the_type(cls, concepts: list[Concept], info: ValidationInfo) -> list:
        question_type = info.data.get("question_type")
        if question_type is None:
            return concepts
        if question_type not in SEMANTIC_TYPES:
            if concepts:
                raise ValueError("must be empty: this question type is human-marked only")
            return concepts
        low, high = CONCEPTS_PER_RUBRIC
        if not low <= len(concepts) <= high:
            raise ValueError(f"needs {low} to {high} concepts")
        _unique_ids(concepts, "concept")
        rule_ids = [rule.id for concept in concepts for rule in concept.caution_rules]
        if len(set(rule_ids)) != len(rule_ids):
            raise ValueError("caution rule ids must be unique in the rubric")
        return concepts

    @field_validator("human_criteria")
    @classmethod
    def _criteria_for_the_type(cls, criteria: list[HumanCriterion], info: ValidationInfo) -> list:
        question_type = info.data.get("question_type")
        if question_type is not None and question_type not in SEMANTIC_TYPES and not criteria:
            raise ValueError("required for this question type")
        return _unique_ids(criteria, "criterion")

    @field_validator("source_refs")
    @classmethod
    def _distinct_sources(cls, ids: list[str]) -> list[str]:
        if len(set(ids)) != len(ids):
            raise ValueError("must not repeat")
        return ids


class RubricCreated(BaseModel):
    id: str
    rubric_id: str
    version: int
    status: ContentStatus


class RubricSummary(BaseModel):
    """API-47."""

    id: str
    rubric_id: str
    version: int
    question_type: RubricType
    title: str
    subject_id: str
    status: ContentStatus
    concept_count: int
    criterion_count: int
    updated_at: datetime | None = None


class RubricDetail(BaseModel):
    """API-48. Admin routes only."""

    id: str
    rubric_id: str
    version: int
    question_type: RubricType
    title: str
    subject_id: str
    model_answer: str | None = None
    concepts: list[Concept]
    human_criteria: list[HumanCriterion]
    source_refs: list[str]
    # Server-set. Changes whenever anything the evaluator encodes changes, so M05 can key
    # its cached concept/alias vectors on (model, concepts_hash).
    concepts_hash: str
    # "TEAM_WRITTEN": a project practice rubric, not an official FPSC marking scheme.
    authorship: Literal["TEAM_WRITTEN"] = "TEAM_WRITTEN"
    status: ContentStatus
    revision: int
    approved_by: str | None = None
    approved_at: datetime | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None


class RubricUpdate(_Strict):
    """API-49. Send only what changes. `question_type` cannot change.

    Loosely typed on purpose: the service merges these over the stored version and checks
    the result with `RubricCreate`, so the rules live in one place. Lists replace whole.
    """

    expected_revision: int = Field(ge=1)
    title: Any = None
    subject_id: Any = None
    model_answer: Any = None
    concepts: Any = None
    human_criteria: Any = None
    source_refs: Any = None


class RubricRevised(BaseModel):
    id: str
    version: int
    status: ContentStatus
