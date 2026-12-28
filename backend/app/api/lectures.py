"""M13 lecture routes: API-24 GET /lectures and GET /lectures/{id}."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser
from app.schemas.common import Page
from app.schemas.lectures import LectureCard, LectureQuery, LectureRelated
from app.services import lectures

router = APIRouter(prefix="/lectures", tags=["lectures"])


@router.get("")
def list_lectures(query: Annotated[LectureQuery, Query()], auth: CurrentUser) -> Page[LectureCard]:
    return lectures.list_lectures(query)


@router.get("/{lecture_id}")
def read_lecture(lecture_id: str, auth: CurrentUser) -> LectureCard:
    return lectures.read_lecture(lecture_id)


@router.get("/{lecture_id}/related")
def read_related(lecture_id: str, auth: CurrentUser) -> LectureRelated:
    return lectures.related(lecture_id)
