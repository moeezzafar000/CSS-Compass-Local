"""M08 learning assistant (API-25 POST /assistant/guidance, SRS 4.9.3, FR-041 to FR-045).

Core mode only: retrieved approved passages, a reviewed outline template and rule-based
suggestions, labelled "Retrieved guidance". No generative model is used, so nothing here is
RAG and no text is written for the student.
"""

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    ValidationInfo,
    field_validator,
)

from app.schemas.common import ObjectIdStr

MAX_QUERY_CHARS = 1000  # FR-041 (the contracts doc said 500; the SRS wins, see decisions D8)
MAX_DRAFT_WORDS = 600
MAX_DRAFT_CHARS = 8000  # a hard byte guard before the word count

OUTPUT_LABEL = "Retrieved guidance"


class GuidanceMode(StrEnum):
    EXPLAIN = "EXPLAIN"  # FR-042: approved passages
    OUTLINE = "OUTLINE"  # FR-043: reviewed outline template with retrieved topic points
    IMPROVE = "IMPROVE"  # FR-044: structure suggestions and links for points not found


class GuidanceStatus(StrEnum):
    OK = "OK"
    NO_CONTEXT = "NO_CONTEXT"  # nothing reached the retrieval threshold (insufficient evidence)


Query = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_QUERY_CHARS)
]


class GuidanceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic_id: ObjectIdStr
    query: Query
    context_resource_id: ObjectIdStr | None = None
    mode: GuidanceMode = GuidanceMode.EXPLAIN
    # validate_default: an IMPROVE request without draft_text still reaches the check below.
    draft_text: str | None = Field(default=None, max_length=MAX_DRAFT_CHARS, validate_default=True)

    @field_validator("draft_text")
    @classmethod
    def _draft_matches_mode(cls, value: str | None, info: ValidationInfo) -> str | None:
        draft = (value or "").strip()
        improve = info.data.get("mode") is GuidanceMode.IMPROVE
        if improve and not draft:
            raise ValueError("draft_text is required for IMPROVE")
        if not improve and draft:
            raise ValueError("draft_text is only accepted for IMPROVE")
        if len(draft.split()) > MAX_DRAFT_WORDS:
            raise ValueError(f"draft_text is over {MAX_DRAFT_WORDS} words")
        return draft or None


class Citation(BaseModel):
    """Points into a published resource's text: `body_markdown[start:end]`, or the text read
    from its PDF when `field` is "file" (a note page cannot show that text, so it has no link)."""

    resource_id: str
    title: str
    revision: int
    start: int
    end: int
    field: Literal["body", "file"] = "body"


class Passage(Citation):
    type: str
    excerpt: str
    score: float  # cosine similarity to the query; a retrieval score, never a mark


class OutlinePoint(BaseModel):
    text: str  # one sentence copied from an approved passage, never rewritten
    citation: Citation


class OutlineSection(BaseModel):
    heading: str
    guidance: str
    points: list[OutlinePoint] = []


class Outline(BaseModel):
    template_id: str
    template_version: int
    title: str
    note: str
    sections: list[OutlineSection]


class Suggestion(BaseModel):
    rule_id: str  # names the rule, e.g. "writing:conclusion" or "retrieval:point-not-found"
    title: str
    message: str
    resource: Citation | None = None


class TopicRef(BaseModel):
    id: str
    name: str
    subject_id: str
    subject_name: str | None


class RetrievalInfo(BaseModel):
    threshold: float
    best_score: float | None  # also below the threshold, for transparency
    model_hash: str


class CatalogueReading(BaseModel):
    resource_id: str
    title: str


class GuidanceResponse(BaseModel):
    reading: CatalogueReading | None = None
    status: GuidanceStatus
    mode: GuidanceMode
    output_label: Literal["Retrieved guidance"] = OUTPUT_LABEL
    guidance: str  # one plain sentence describing what follows
    topic: TopicRef
    highlights: list[OutlinePoint] = []
    passages: list[Passage]
    citations: list[Citation]  # every resource shown, each one PUBLISHED at response time
    outline: Outline | None = None
    suggestions: list[Suggestion] = []
    method: str
    retrieval: RetrievalInfo
