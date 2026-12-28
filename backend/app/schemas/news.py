"""M07 current affairs: API-23 (student list), API-33 (queue import), API-34 (import status),
plus the admin reads and edits the review screen needs. See docs/modules/M07.md.

Only a title, a short excerpt, the link and the date are kept from a feed. Never full articles.
"""

from datetime import datetime
from enum import StrEnum
from typing import Annotated, Literal

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    StringConstraints,
    field_validator,
)

from app.schemas.common import ObjectIdStr
from app.schemas.content import ContentStatus

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=3, max_length=300)]
Summary = Annotated[str, StringConstraints(strip_whitespace=True, min_length=10, max_length=600)]
SourceName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=2, max_length=120)]


class Category(StrEnum):
    """The six configured categories (FR-039)."""

    PAKISTAN = "PAKISTAN"
    INTERNATIONAL = "INTERNATIONAL"
    ECONOMY = "ECONOMY"
    ENVIRONMENT = "ENVIRONMENT"
    SCIENCE_TECH = "SCIENCE_TECH"
    GOVERNANCE = "GOVERNANCE"


class ArticleQuery(BaseModel):
    """API-23 query string. Unknown parameters are rejected."""

    model_config = ConfigDict(extra="forbid")

    category: Category | None = None
    subject_id: ObjectIdStr | None = None
    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=20, ge=1, le=50)


class SubjectLink(BaseModel):
    """A CSS subject an item belongs to, worked out from its categories (D46)."""

    id: str
    code: str
    name: str


class ArticleCard(BaseModel):
    """API-23 item. `text` is the admin summary when there is one, else the feed excerpt."""

    id: str
    title: str
    text: str
    text_kind: Literal["SUMMARY", "EXCERPT"]
    categories: list[Category]
    subjects: list[SubjectLink] = []
    source_name: str
    source_url: str
    published_at: datetime
    reviewed_at: datetime | None


class SameTitle(BaseModel):
    """An older item with the same normalised headline. Both stay separate entries (FR-037)."""

    id: str
    title: str
    source_name: str
    status: ContentStatus


class ClassifierNote(BaseModel):
    """What the trained classifier said about an imported item (D39). A suggestion only."""

    version: str
    label: Category | Literal["NOT_RELEVANT"]
    confidence: float


class AdminArticle(BaseModel):
    """Admin list row: what the reviewer needs, including why an item was held."""

    id: str
    title: str
    permitted_excerpt: str | None
    summary: str | None
    categories: list[Category]
    matched_terms: list[str]
    score: float
    review_flag: (
        Literal["AMBIGUOUS", "WEAK", "DUPLICATE_TITLE", "LOW_CONFIDENCE", "NOT_RELEVANT"] | None
    )
    classifier: ClassifierNote | None = None  # None: sorted by the keyword rules, or older
    same_title_as: SameTitle | None = None
    origin: Literal["RSS", "MANUAL"]
    source_name: str
    source_url: str
    published_at: datetime
    status: ContentStatus
    revision: int


class ArticleCreate(BaseModel):
    """Manual entry, the fallback when the feed is off. The admin writes the summary."""

    model_config = ConfigDict(extra="forbid")

    title: Title
    summary: Summary
    source_name: SourceName
    source_url: HttpUrl
    published_at: datetime
    categories: list[Category] = Field(default_factory=list, max_length=3)

    @field_validator("source_url")
    @classmethod
    def _short_url(cls, value: HttpUrl) -> HttpUrl:
        if len(str(value)) > 2000:
            raise ValueError("too long")
        return value


class ArticleUpdate(BaseModel):
    """Correct the category or write the summary. Only DRAFT and REJECTED items change."""

    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=1)
    categories: list[Category] | None = Field(default=None, max_length=3)
    summary: Summary | None = None
    title: Title | None = None


class ArticleState(BaseModel):
    id: str
    status: ContentStatus
    revision: int


class SyncRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    source_id: ObjectIdStr | None = None


class JobAccepted(BaseModel):
    job_id: str
    state: Literal["QUEUED"] = "QUEUED"


class JobStatus(BaseModel):
    id: str
    source_id: str
    state: Literal["QUEUED", "RUNNING", "DONE", "FAILED"]
    fetched: int
    kept: int
    duplicates: int
    rejected: int
    held: int
    last_error: str | None
    updated_at: datetime
    finished_at: datetime | None
    last_success_at: datetime | None


class FeedSource(BaseModel):
    """The one allowlisted source. `configured` is false until NEWS_FEED_URL is set."""

    configured: bool
    source_id: str | None
    name: str | None
    last_success_at: datetime | None
    last_job_id: str | None
