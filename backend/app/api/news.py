"""M07 routes: API-23 (student), API-33 and API-34 (admin), and the admin review screen's data."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Query

from app.api.deps import AdminUser, CurrentUser
from app.api.paging import PageNumber, PageSize
from app.schemas.common import Page
from app.schemas.content import ContentStatus
from app.schemas.news import (
    AdminArticle,
    ArticleCard,
    ArticleCreate,
    ArticleQuery,
    ArticleState,
    ArticleUpdate,
    Category,
    FeedSource,
    JobAccepted,
    JobStatus,
    SyncRequest,
)
from app.services import news_admin, news_import

router = APIRouter(tags=["current-affairs"])


@router.get("/current-affairs")
def list_current_affairs(
    query: Annotated[ArticleQuery, Query()], auth: CurrentUser
) -> Page[ArticleCard]:
    return news_admin.list_published(query)


@router.post("/admin/current-affairs/sync", status_code=202)
def queue_import(body: SyncRequest, tasks: BackgroundTasks, auth: AdminUser) -> JobAccepted:
    accepted = news_import.queue(body)
    tasks.add_task(news_import.run_job, accepted.job_id)
    return accepted


@router.get("/admin/jobs/{job_id}")
def read_job(job_id: str, auth: AdminUser) -> JobStatus:
    return news_import.read_job(job_id)


@router.get("/admin/current-affairs/source")
def read_source(auth: AdminUser) -> FeedSource:
    return news_import.read_source()


@router.get("/admin/current-affairs")
def list_admin(
    auth: AdminUser,
    status: ContentStatus | None = None,
    category: Category | None = None,
    page: PageNumber = 1,
    page_size: PageSize = 20,
) -> Page[AdminArticle]:
    return news_admin.list_admin(status, category, page, page_size)


@router.post("/admin/current-affairs", status_code=201)
def create_item(body: ArticleCreate, auth: AdminUser) -> ArticleState:
    return news_import.create_manual(body, auth.user_id)


@router.patch("/admin/current-affairs/{article_id}")
def revise_item(article_id: str, body: ArticleUpdate, auth: AdminUser) -> ArticleState:
    return news_admin.revise(article_id, body, auth.user_id)
