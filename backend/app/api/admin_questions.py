from typing import Annotated

from fastapi import APIRouter, Body, Query

from app.api.deps import AdminUser
from app.api.paging import PageNumber, PageSize
from app.schemas.common import ObjectIdStr, Page
from app.schemas.content import ContentStatus
from app.schemas.questions import (
    QuestionCreate,
    QuestionCreated,
    QuestionDetail,
    QuestionRevised,
    QuestionSummary,
    QuestionType,
    QuestionUpdate,
)
from app.services import question_admin_service

router = APIRouter(prefix="/admin/questions", tags=["admin"])

TypeFilter = Annotated[QuestionType | None, Query(alias="type")]


@router.get("")
def list_questions(
    auth: AdminUser,
    status: ContentStatus | None = None,
    question_type: TypeFilter = None,
    topic_id: ObjectIdStr | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Page[QuestionSummary]:
    return question_admin_service.list_versions(status, question_type, topic_id, page, page_size)


@router.get("/{version_id}")
def read_question(version_id: str, auth: AdminUser) -> QuestionDetail:
    return question_admin_service.read(version_id)


@router.post("", status_code=201)
def create_question(body: Annotated[QuestionCreate, Body()], auth: AdminUser) -> QuestionCreated:
    return question_admin_service.create(body)


@router.patch("/{version_id}")
def revise_question(version_id: str, body: QuestionUpdate, auth: AdminUser) -> QuestionRevised:
    return question_admin_service.revise(version_id, body)
