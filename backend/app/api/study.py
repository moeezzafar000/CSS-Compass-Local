"""M02 routes: API-07 subjects, API-08 topics, API-09 to 11 materials."""

from typing import Annotated

from fastapi import APIRouter, Query, Request, Response
from fastapi.responses import FileResponse

from app.api.deps import CurrentUser
from app.schemas.common import Page
from app.schemas.resources import ResourceCard
from app.schemas.study import (
    Items,
    MaterialDetail,
    MaterialQuery,
    SubjectOut,
    SubjectQuery,
    TopicOut,
    TopicQuery,
)
from app.services import content_common, local_papers, materials

router = APIRouter(tags=["study material"])


@router.get("/subjects")
def list_subjects(query: Annotated[SubjectQuery, Query()], auth: CurrentUser) -> Items[SubjectOut]:
    return Items(items=materials.list_subjects(query))


@router.get("/topics")
def list_topics(query: Annotated[TopicQuery, Query()], auth: CurrentUser) -> Items[TopicOut]:
    return Items(items=materials.list_topics(query))


@router.get("/materials")
def search_materials(
    query: Annotated[MaterialQuery, Query()], auth: CurrentUser
) -> Page[ResourceCard]:
    return materials.search(query, auth.user_id)


@router.get("/materials/{resource_id}")
def read_material(resource_id: str, auth: CurrentUser) -> MaterialDetail:
    # M01 (API-41 POST /me/activity) records an OPEN from the screen, not here.
    return materials.read(resource_id, auth.user_id)


@router.get("/materials/{resource_id}/file")
def download_file(resource_id: str, auth: CurrentUser) -> FileResponse:
    path, name = materials.file_for_download(resource_id)
    return FileResponse(path, media_type="application/pdf", filename=name)


@router.get("/materials/{resource_id}/local-paper", response_class=Response)
def local_paper(resource_id: str, auth: CurrentUser, request: Request) -> Response:
    if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        raise content_common.not_found()
    return Response(
        content=materials.local_paper(resource_id),
        media_type="application/pdf",
        headers={"Cache-Control": "private, no-store", "Content-Disposition": "inline"},
    )


@router.get("/reading-files")
def reading_files(auth: CurrentUser, request: Request) -> list[str]:
    if not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        return []
    return [key for key, entry in local_papers.references().items() if local_papers.pinned(entry)]


@router.get("/reading-files/{key}", response_class=Response)
def reading_file(key: str, auth: CurrentUser, request: Request) -> Response:
    entry = local_papers.references().get(key)
    if not entry or not request.client or request.client.host not in {"127.0.0.1", "::1"}:
        raise content_common.not_found()
    data = local_papers.pinned(entry)
    if not data:
        raise content_common.not_found()
    return Response(content=data, media_type="application/pdf",
                    headers={"Cache-Control": "private, no-store", "Content-Disposition": "inline"})
