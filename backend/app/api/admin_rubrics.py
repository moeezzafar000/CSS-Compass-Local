"""API-30, API-47 to API-49: rubric versions (M05). Publishing goes through API-32."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import AdminUser
from app.api.paging import PageNumber, PageSize
from app.schemas.common import ObjectIdStr, Page
from app.schemas.content import ContentStatus
from app.schemas.rubrics import (
    RubricCreate,
    RubricCreated,
    RubricDetail,
    RubricRevised,
    RubricSummary,
    RubricType,
    RubricUpdate,
)
from app.services import rubric_admin_service

router = APIRouter(prefix="/admin/rubrics", tags=["admin"])

TypeFilter = Annotated[RubricType | None, Query(alias="type")]


@router.get("")
def list_rubrics(
    auth: AdminUser,
    status: ContentStatus | None = None,
    question_type: TypeFilter = None,
    subject_id: ObjectIdStr | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Page[RubricSummary]:
    return rubric_admin_service.list_versions(status, question_type, subject_id, page, page_size)


@router.get("/{version_id}")
def read_rubric(version_id: str, auth: AdminUser) -> RubricDetail:
    return rubric_admin_service.read(version_id)


@router.post("", status_code=201)
def create_rubric(body: RubricCreate, auth: AdminUser) -> RubricCreated:
    return rubric_admin_service.create(body)


@router.patch("/{version_id}")
def revise_rubric(version_id: str, body: RubricUpdate, auth: AdminUser) -> RubricRevised:
    return rubric_admin_service.revise(version_id, body)
