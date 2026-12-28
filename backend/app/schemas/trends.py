"""M06 API-22 GET /topics/trends. Past-paper history only: never a forecast."""

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.common import ObjectIdStr


class TrendQuery(BaseModel):
    """Query string. `subject_id` is required: a paper belongs to one subject."""

    model_config = ConfigDict(extra="forbid")

    subject_id: ObjectIdStr
    from_year: int | None = Field(default=None, ge=1900, le=2100)
    to_year: int | None = Field(default=None, ge=1900, le=2100)

    @model_validator(mode="after")
    def _years_in_order(self) -> "TrendQuery":
        if None not in (self.from_year, self.to_year) and self.from_year > self.to_year:
            raise ValueError("from_year must not be after to_year")
        return self


class SourceQuestion(BaseModel):
    """FR-031: the paper year and question number a count came from."""

    year: int
    question_no: int | None  # null only for older records that were imported without one
    # FR-032: how many topics the question is tagged with. Above 1, it counts under each.
    topic_count: int = 1


class PaperInventory(BaseModel):
    year: int
    questions: int  # published, tagged questions recorded for this paper
    weight: float  # recency weight 1 / (1 + latest paper year - year), the input to R
    # D53: how many questions the real paper had, from the paper inventory; null if not recorded
    expected_questions: int | None = None


class UnavailablePaper(BaseModel):
    """D53: a paper the inventory marks as not obtainable, with the admin's reason."""

    year: int
    reason: str


class TrendItem(BaseModel):
    topic_id: str
    name: str
    count: int  # papers in which the topic appeared, counted once per paper
    years: list[int]  # those papers, oldest first
    last_year: int  # latest paper in which the topic appeared
    frequency: float  # F = count / papers counted
    recency: float  # R = weight of those papers / weight of all papers
    rank: int  # 1 = highest H; ties on H break by count, then topic code
    score: float  # H = 0.7 F + 0.3 R, 0 to 1
    questions: list[SourceQuestion]  # the underlying records, oldest paper first


class TrendsOut(BaseModel):
    rule_version: str
    papers_counted: int
    questions_counted: int
    paper_years: list[int]  # the papers counted, oldest first
    min_papers: int
    enough_data: bool  # False below min_papers: still ranked, but with a small-inventory warning
    message: str
    # FR-031: what was counted and what is known to be missing.
    papers: list[PaperInventory]
    missing_years: list[int]  # years with no paper between the first and last one counted
    unavailable: list[UnavailablePaper] = []  # D53: papers recorded as not obtainable
    multi_topic_questions: int = 0  # FR-032: questions tagged with more than one topic
    limitations: list[str]
    items: list[TrendItem]
