"""Source names for the admin pickers (D38). Read only."""

from fastapi import APIRouter

from app.api.deps import AdminUser
from app.schemas.sources import SourceName
from app.services import source_service

router = APIRouter(prefix="/admin/sources", tags=["admin"])


@router.get("")
def list_sources(auth: AdminUser) -> list[SourceName]:
    return source_service.list_names()
