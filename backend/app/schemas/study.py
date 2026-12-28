"""M02 study material: subjects, topics, material search and bookmarks (API-07 to 13, 39)."""

from datetime import datetime
from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.schemas.common import ObjectIdStr
from app.schemas.resources import Chapter, ResourceCard, ResourceType, Year


class Items[T](BaseModel):
    """A short list that is never paged (subjects, topics)."""

    items: list[T]


class SubjectGroup(StrEnum):
    COMPULSORY = "COMPULSORY"
    OPTIONAL = "OPTIONAL"


class SubjectQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    group: SubjectGroup | None = None


class SubjectOut(BaseModel):
    id: str
    code: str
    name: str
    group: SubjectGroup
    syllabus_version: str
    available_content_count: int
    display_order: int


class TopicQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    subject_id: ObjectIdStr | None = None
    parent_id: ObjectIdStr | None = None


class TopicOut(BaseModel):
    id: str
    subject_id: str
    parent_id: str | None = None
    code: str
    name: str
    available_content_count: int


SearchText = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]


class MaterialQuery(BaseModel):
    """API-09 query string. Unknown parameters are rejected (422)."""

    model_config = ConfigDict(extra="forbid")

    q: SearchText | None = None
    subject_id: ObjectIdStr | None = None
    topic_id: ObjectIdStr | None = None
    type: ResourceType | None = None
    year: Year | None = None
    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=20, ge=1, le=50)


class BookmarkQuery(BaseModel):
    model_config = ConfigDict(extra="forbid")

    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=20, ge=1, le=50)


class MaterialDetail(ResourceCard):
    """API-10. The Markdown body of a note; articles and videos carry their link instead.

    Never the file key: the PDF is only reachable through API-11, and `has_file` says whether
    that route can serve one. `downloadable` is false when the source is not cleared for it.
    """

    body_markdown: str | None = None
    local_pdf: bool = False
    video_url: str | None = None
    canonical_url: str | None = None
    # BOOK only (FR-009, FR-062); empty when none are recorded.
    chapters: list[Chapter] = []
    downloadable: bool
    revision: int
    published_at: datetime | None = None
    subject_name: str | None = None
    topic_names: list[str]


class BookmarkOut(BaseModel):
    resource_id: str
    bookmarked: bool
    created_at: datetime
