"""T5 mock papers: the FPSC paper layout of a MOCK_PAPER attempt (docs/modules/M03.md).

A mock paper is an M03 attempt with `mode: MOCK_PAPER` plus a `paper` layout: parts or
sections in paper order, which questions each holds, how many to answer, and the Part I
time limit. Marks still come only from M09 (API-18); the paper result groups them by
section and never adds a stand-in 0 for a mark that does not exist.
"""

from datetime import datetime

from pydantic import BaseModel


class PaperSection(BaseModel):
    """One part or section of the paper.

    `attempt` is how many questions count (all of them when `compulsory`). The server
    refuses an answer to one more question than that. `closes_at` is set only for a part
    with its own time (Part I, collected after 30 minutes). `opens_after` names the part that
    must close first (Part II opens when Part I is handed in or its time ends).
    """

    key: str
    title: str
    instructions: list[str]
    question_ids: list[str]
    # Paper numbering, in step with `question_ids`: "1 (i)" ... for the MCQ part, then 2, 3 ...
    numbers: list[str]
    question_count: int
    attempt: int
    compulsory: bool
    max_mark: float
    minutes: int | None = None
    closes_at: datetime | None = None
    opens_after: str | None = None


class PaperLayout(BaseModel):
    """`full_size` is false when the question bank is too small for the real layout: the
    paper then has fewer questions and its time is scaled to the marks (`notes` says so)."""

    title: str
    instructions: list[str]
    total_marks: float
    total_minutes: int
    full_size: bool
    notes: list[str]
    sections: list[PaperSection]


class PaperPreview(BaseModel):
    """GET /mock-papers/{subject_id}: what a paper would look like now, without questions.
    `question_ids` in each section is empty."""

    subject_id: str
    layout: PaperLayout


class SectionClosed(BaseModel):
    """POST /attempts/{id}/sections/{key}/close: Part I handed in early."""

    attempt_id: str
    section_key: str
    closes_at: datetime
    revision: int


class PaperQuestionResult(BaseModel):
    """`counted` is false for an optional question left unanswered (it is not part of the
    total, as in the real paper). `mark` is M09's mark, null when there is none."""

    question_id: str
    number: str
    answered: bool
    counted: bool
    mark: float | None
    max_mark: float
    item_status: str | None
    # The question's type from the frozen snapshot (A1.18). Null only for an older client.
    type: str | None = None


class PaperSectionResult(BaseModel):
    """`mark` is null until every counted answer in the section has a real mark (written
    answers get feedback, not an automatic mark). A counted question left unanswered
    scores nothing, as in the exam; `unanswered_required` says how many."""

    key: str
    title: str
    attempt: int
    answered: int
    unanswered_required: int
    awaiting_mark: int
    mark: float | None
    max_mark: float
    questions: list[PaperQuestionResult]
    marked_mark: float | None = None
    marked_max: float = 0.0
    unmarked: int = 0
    unmarked_max: float = 0.0


class PaperSubtotal(BaseModel):
    """The provisional subtotal of a paper that is not fully marked (A1.18, FR-052): the
    marks that exist, out of the marks they are worth, plus what is still unmarked. `mark`
    is null when no mark exists yet. `summary` is the line to show, for example
    "8/10 objective marks · writing unmarked". It is not a prediction and never a total."""

    mark: float | None
    max_mark: float
    unmarked_questions: int
    unmarked_max: float
    summary: str


class PaperResults(BaseModel):
    """GET /attempts/{id}/paper-results. `total_mark` is null unless every section has a
    mark. Never an exam prediction. `subtotal` is null while the paper is not marked."""

    attempt_id: str
    status: str
    title: str
    total_mark: float | None
    total_max: float
    message: str
    sections: list[PaperSectionResult]
    subtotal: PaperSubtotal | None = None
