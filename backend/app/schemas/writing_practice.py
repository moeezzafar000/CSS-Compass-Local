"""M03 writing practice from past papers (D60): the list a student picks from."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ObjectIdStr


class WritingPracticeQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: ObjectIdStr | None = None
    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=20, ge=1, le=50)


class WritingPracticeItem(BaseModel):
    """One practice question. Never the paper's own wording and never a mark."""

    question_id: str
    subject_id: str
    prompt: str
    label: str  # "Based on Pakistan Affairs 2016, Q2"
    year: int
    question_no: int
    paper_url: str
    paper_kind: Literal["FPSC", "THIRD_PARTY"]
    word_limit: int | None
    notice: str  # says plainly that wording is the project's and nothing is marked
