"""M13 lectures (API-24). A lecture is a PUBLISHED VIDEO resource: a YouTube link plus details."""

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.common import ObjectIdStr
from app.schemas.recommendations import PracticeHint
from app.schemas.resources import ResourceCard


class LectureQuery(BaseModel):
    """Query string: optional filters and paging. Unknown parameters are rejected."""

    model_config = ConfigDict(extra="forbid")

    subject_id: ObjectIdStr | None = None
    topic_id: ObjectIdStr | None = None
    page: int = Field(default=1, ge=1, le=1_000_000)
    page_size: int = Field(default=20, ge=1, le=50)


class LectureCard(ResourceCard):
    """API-24 item: the shared ResourceCard plus what the lecture screens need.

    `subject_name` and `topic_names` are added so the screens need no second lookup.
    `youtube_video_id` is null when the stored link is not a YouTube video link; the player
    then shows no video rather than loading an unknown site.
    """

    video_url: str
    youtube_video_id: str | None
    channel: str | None
    duration_min: int | None
    subject_name: str | None
    topic_names: list[str]


class LectureRelated(BaseModel):
    """FR-075: approved notes and practice that share the lecture's subject and topic tags.

    `practice` is null when the lecture has no topic to practise; `practice_questions` is how many
    published questions it would draw from (0 means: tell the student there are none yet).
    """

    notes: list[ResourceCard]
    practice: PracticeHint | None
    practice_questions: int
