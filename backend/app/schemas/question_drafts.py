"""M06 API-31: generate a template question draft (FR-034, FR-035)."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ObjectIdStr
from app.schemas.content import ContentStatus


class DraftRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    topic_id: ObjectIdStr
    template_id: str = Field(min_length=1, max_length=40)
    # The study sources the prompt points at (FR-034 "source references"). At least one.
    source_ids: list[ObjectIdStr] = Field(min_length=1, max_length=5)


class RubricSuggestion(BaseModel):
    id: str
    title: str


class DraftCreated(BaseModel):
    id: str
    question_id: str
    version: int
    status: ContentStatus
    generator: str  # "TEMPLATE": a language-model draft would carry its own label
    template_id: str
    prompt: str
    # What an admin still has to add before the draft can be submitted.
    missing: list[str]
    # Published rubrics for this subject and question type: suggestions only, an admin
    # chooses (a rubric is never attached for them).
    suggested_rubrics: list[RubricSuggestion] = []


class TemplateOut(BaseModel):
    id: str
    version: int
    type: str
    label: str
    example: str
