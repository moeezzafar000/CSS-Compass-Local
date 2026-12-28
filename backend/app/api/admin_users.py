from typing import Literal
from fastapi import APIRouter, Query

from app.api.deps import AdminUser
from app.api.paging import PageNumber, PageSize
from app.schemas.admin_users import UserStatusUpdate
from app.schemas.common import Page
from app.schemas.user import SafeUser, UserStatus
from app.services import user_admin_service

router = APIRouter(prefix="/admin/users", tags=["admin"])


@router.get("")
def list_users(
    auth: AdminUser,
    status: UserStatus | None = None,
    role: Literal["STUDENT", "ADMIN"] | None = None,
    q: str = Query("",max_length=100),
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Page[SafeUser]:
    return user_admin_service.list_users(status, page, page_size, role, q)


@router.patch("/{user_id}/status")
def set_user_status(user_id: str, body: UserStatusUpdate, auth: AdminUser) -> SafeUser:
    return user_admin_service.set_status(user_id, body, auth.user_id)
