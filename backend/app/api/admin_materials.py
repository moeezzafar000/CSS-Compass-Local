from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import AdminUser
from app.api.paging import PageNumber, PageSize
from app.schemas.common import Page
from app.schemas.content import ContentStatus
from app.schemas.resources import (
    AdminMaterialCard,
    AdminMaterialDetail,
    MaterialCreate,
    MaterialState,
    MaterialUpdate,
    ResourceType,
    WithdrawRequest,
)
from app.services import resource_admin_service

router = APIRouter(prefix="/admin/materials", tags=["admin"])

TypeFilter = Annotated[ResourceType | None, Query(alias="type")]


@router.get("")
def list_materials(
    auth: AdminUser,
    status: ContentStatus | None = None,
    resource_type: TypeFilter = None,
    q: str = Query("",max_length=100),
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Page[AdminMaterialCard]:
    return resource_admin_service.list_materials(status, resource_type, page, page_size,q)


@router.get("/{resource_id}")
def read_material(resource_id: str, auth: AdminUser) -> AdminMaterialDetail:
    return resource_admin_service.read(resource_id)


@router.post("", status_code=201)
def create_material(body: MaterialCreate, auth: AdminUser) -> MaterialState:
    return resource_admin_service.create(body)


@router.patch("/{resource_id}")
def revise_material(resource_id: str, body: MaterialUpdate, auth: AdminUser) -> MaterialState:
    return resource_admin_service.revise(resource_id, body)


@router.delete("/{resource_id}", status_code=204)
def withdraw_material(resource_id: str, body: WithdrawRequest, auth: AdminUser) -> None:
    resource_admin_service.withdraw(resource_id, body, auth.user_id)
