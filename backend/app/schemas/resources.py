from datetime import datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    HttpUrl,
    SerializerFunctionWrapHandler,
    StringConstraints,
    field_validator,
    model_serializer,
)

from app.schemas.common import ObjectIdStr, TopicIds
from app.schemas.content import ContentStatus, Reason
from app.schemas.files import FileKey

Title = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
# Not stripped: leading spaces mean something in Markdown. Must contain some text.
Markdown = Annotated[str, StringConstraints(max_length=200_000, pattern=r"\S")]
Year = Annotated[int, Field(ge=1950, le=2100)]
# A1.15 (FR-009, FR-060, FR-062). Optional: a missing author or chapter list is shown as missing.
Author = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)]
ChapterTitle = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=200)
]
PageRange = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=40)]
MAX_CHAPTERS = 60


class ResourceType(StrEnum):
    NOTE = "NOTE"
    PAPER = "PAPER"
    MODEL_ANSWER = "MODEL_ANSWER"
    BOOK = "BOOK"
    ARTICLE = "ARTICLE"
    VIDEO = "VIDEO"


class Chapter(BaseModel):
    """One chapter of a book (FR-062 "chapter details"): its title, and the pages when known."""

    model_config = ConfigDict(extra="forbid")

    title: ChapterTitle
    pages: PageRange | None = None

    @model_serializer(mode="wrap")
    def _omit_missing_pages(self, handler: SerializerFunctionWrapHandler) -> dict[str, Any]:
        data = handler(self)
        if data.get("pages") is None:
            data.pop("pages", None)  # never a stand-in: no pages recorded means none are shown
        return data


Chapters = Annotated[list[Chapter], Field(min_length=1, max_length=MAX_CHAPTERS)]


class MaterialCreate(BaseModel):
    """API-26. Which content fields are required depends on `type`."""

    model_config = ConfigDict(extra="forbid")

    type: ResourceType
    title: Title
    subject_id: ObjectIdStr
    topic_ids: TopicIds
    source_id: ObjectIdStr
    year: Year | None = None
    file_key: FileKey | None = None
    body_markdown: Markdown | None = None
    video_url: HttpUrl | None = None
    canonical_url: HttpUrl | None = None
    author: Author | None = None
    chapters: Chapters | None = None  # BOOK only (checked with the type rules)


class MaterialUpdate(BaseModel):
    """API-27. Send only what changes. `type` cannot change."""

    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=1)
    title: Title | None = None
    subject_id: ObjectIdStr | None = None
    topic_ids: TopicIds | None = None
    source_id: ObjectIdStr | None = None
    year: Year | None = None
    file_key: FileKey | None = None
    body_markdown: Markdown | None = None
    video_url: HttpUrl | None = None
    canonical_url: HttpUrl | None = None
    # null clears them; leaving a field out keeps what is stored.
    author: Author | None = None
    chapters: Chapters | None = None

    @field_validator("title", "subject_id", "topic_ids", "source_id", mode="before")
    @classmethod
    def _required_cannot_be_cleared(cls, value: object) -> object:
        if value is None:
            raise ValueError("must not be null")
        return value


class MaterialState(BaseModel):
    id: str
    revision: int
    status: ContentStatus


class SourceKind(StrEnum):
    OFFICIAL_PAPER = "OFFICIAL_PAPER"
    BOOK = "BOOK"
    TEAM_AUTHORED = "TEAM_AUTHORED"
    NEWS = "NEWS"
    VIDEO = "VIDEO"


class SourceRef(BaseModel):
    id: str
    publisher: str
    title: str
    url: str | None = None
    access_date: datetime
    source_kind: SourceKind


class ResourceCard(BaseModel):
    """Shared list shape for resources. Never carries the file key or the body."""

    id: str
    type: ResourceType
    title: str
    subject_id: str
    topic_ids: list[str]
    year: int | None = None
    # FR-009 / FR-060: who wrote it, when recorded. Null means "not recorded", never a guess.
    author: str | None = None
    source: SourceRef | None
    has_file: bool
    bookmarked: bool


class AdminMaterialCard(ResourceCard):
    """API-42."""

    # `source` stays null until M02 provides sources; the admin still sees the link.
    source_id: str
    status: ContentStatus
    revision: int
    updated_at: datetime


class AdminMaterialDetail(AdminMaterialCard):
    """API-54: one material with its saved content, for the edit screen. No file key."""

    body_markdown: str | None = None
    video_url: str | None = None
    canonical_url: str | None = None
    chapters: list[Chapter] = []


class WithdrawRequest(BaseModel):
    """API-43."""

    model_config = ConfigDict(extra="forbid")

    expected_revision: int = Field(ge=1)
    reason: Reason
