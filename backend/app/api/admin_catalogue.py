"""M10 catalogue admin (FR-053, D54): subjects, topics and sources."""

from fastapi import APIRouter

from app.api.deps import AdminUser
from app.schemas.catalogue import (
    CatalogueCreated,
    SourceCreate,
    SourceOut,
    SourceUpdate,
    SubjectCreate,
    SubjectUpdate,
    TopicCreate,
    TopicUpdate,
)
from app.schemas.common import ObjectIdStr
from app.services import catalogue_admin_service as catalogue

router = APIRouter(prefix="/admin/catalogue", tags=["admin"])


@router.post("/subjects", status_code=201)
def create_subject(body: SubjectCreate, auth: AdminUser) -> CatalogueCreated:
    return catalogue.create_subject(body, auth.user_id)


@router.patch("/subjects/{subject_id}", status_code=204)
def update_subject(subject_id: ObjectIdStr, body: SubjectUpdate, auth: AdminUser) -> None:
    catalogue.update_subject(subject_id, body, auth.user_id)


@router.post("/topics", status_code=201)
def create_topic(body: TopicCreate, auth: AdminUser) -> CatalogueCreated:
    return catalogue.create_topic(body, auth.user_id)


@router.patch("/topics/{topic_id}", status_code=204)
def update_topic(topic_id: ObjectIdStr, body: TopicUpdate, auth: AdminUser) -> None:
    catalogue.update_topic(topic_id, body, auth.user_id)


@router.get("/sources")
def list_sources(auth: AdminUser) -> list[SourceOut]:
    return catalogue.list_sources()


@router.post("/sources", status_code=201)
def create_source(body: SourceCreate, auth: AdminUser) -> CatalogueCreated:
    return catalogue.create_source(body, auth.user_id)


@router.patch("/sources/{source_id}", status_code=204)
def update_source(source_id: ObjectIdStr, body: SourceUpdate, auth: AdminUser) -> None:
    catalogue.update_source(source_id, body, auth.user_id)
