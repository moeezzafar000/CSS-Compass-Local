"""M02 bookmarks: API-12 PUT, API-13 DELETE, API-39 GET /me/bookmarks."""

from typing import Annotated

from fastapi import APIRouter, Query, Response

from app.api.deps import CurrentUser
from app.schemas.common import Page
from app.schemas.resources import ResourceCard
from app.schemas.study import BookmarkOut, BookmarkQuery
from app.services import materials

router = APIRouter(prefix="/me/bookmarks", tags=["study material"])


@router.get("")
def list_bookmarks(
    query: Annotated[BookmarkQuery, Query()], auth: CurrentUser
) -> Page[ResourceCard]:
    return materials.list_bookmarks(query, auth.user_id)


@router.put("/{resource_id}")
def add_bookmark(resource_id: str, auth: CurrentUser) -> BookmarkOut:
    return materials.add_bookmark(resource_id, auth.user_id)


@router.delete("/{resource_id}", status_code=204)
def remove_bookmark(resource_id: str, auth: CurrentUser) -> Response:
    materials.remove_bookmark(resource_id, auth.user_id)
    return Response(status_code=204)
