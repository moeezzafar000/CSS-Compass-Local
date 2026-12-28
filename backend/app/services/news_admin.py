"""M07 admin reads and edits, and the student list (API-23)."""

from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import articles, subjects
from app.schemas.common import FieldIssue, Page
from app.schemas.content import ContentStatus
from app.schemas.news import (
    AdminArticle,
    ArticleCard,
    ArticleQuery,
    ArticleState,
    ArticleUpdate,
    Category,
    SameTitle,
    SubjectLink,
)
from app.services import content_common, news_feed, news_import, news_subjects
from app.services.clock import utc_now


def require_publishable(article: dict[str, Any]) -> None:
    """Every item needs a source, a date and a reviewed category before it goes on (FR-039)."""
    missing = []
    if not article["categories"]:
        missing.append(FieldIssue(path="categories", issue="required"))
    if not (article.get("admin_summary") or article.get("permitted_excerpt")):
        missing.append(FieldIssue(path="summary", issue="required"))
    if missing:
        raise AppError(
            422,
            "VALIDATION_FAILED",
            "Pick a category and make sure there is a summary or excerpt first.",
            fields=missing,
        )


def _links(rows: list[dict[str, Any]]) -> dict[str, SubjectLink]:
    return {
        row["code"]: SubjectLink(id=str(row["_id"]), code=row["code"], name=row["name"])
        for row in rows
    }


def _card(document: dict[str, Any], links: dict[str, SubjectLink]) -> ArticleCard:
    codes = news_subjects.subject_codes(document["categories"])
    summary = document.get("admin_summary")
    return ArticleCard(
        id=str(document["_id"]),
        title=document["title"],
        text=summary or document["permitted_excerpt"],
        text_kind="SUMMARY" if summary else "EXCERPT",
        categories=document["categories"],
        subjects=[links[code] for code in codes if code in links],
        source_name=document["source_name"],
        source_url=document["canonical_url"],
        published_at=document["published_at"],
        reviewed_at=document.get("reviewed_at"),
    )


def list_published(query: ArticleQuery) -> Page[ArticleCard]:
    """API-23: only PUBLISHED items. Drafts, held, rejected and withdrawn ones never show."""
    category = query.category.value if query.category else None
    rows = subjects.find_all_ordered()
    any_of = None
    if query.subject_id is not None:  # a subject means the categories that belong to it
        chosen = next((r for r in rows if str(r["_id"]) == query.subject_id), None)
        any_of = news_subjects.categories_for(chosen["code"]) if chosen else []
    documents, total = articles.find_published_page(
        category, (query.page - 1) * query.page_size, query.page_size, any_of
    )
    links = _links(rows)
    items = [_card(d, links) for d in documents]
    return Page(items=items, page=query.page, page_size=query.page_size, total=total)


def _same_title(
    document: dict[str, Any], names: dict[ObjectId, dict[str, Any]]
) -> SameTitle | None:
    other = names.get(document.get("same_title_as"))  # type: ignore[arg-type]
    if other is None:  # none, an item stored before this field, or one since removed
        return None
    return SameTitle(
        id=str(other["_id"]),
        title=other["title"],
        source_name=other["source_name"],
        status=other["status"],
    )


def _admin(document: dict[str, Any], names: dict[ObjectId, dict[str, Any]]) -> AdminArticle:
    return AdminArticle(
        id=str(document["_id"]),
        title=document["title"],
        permitted_excerpt=document["permitted_excerpt"],
        summary=document.get("admin_summary"),
        categories=document["categories"],
        matched_terms=document["matched_terms"],
        score=document["relevance_score"],
        review_flag=document["review_flag"],
        classifier=document.get("classifier"),
        same_title_as=_same_title(document, names),
        origin=document["origin"],
        source_name=document["source_name"],
        source_url=document["canonical_url"],
        published_at=document["published_at"],
        status=document["status"],
        revision=document["revision"],
    )


def list_admin(
    status: ContentStatus | None, category: Category | None, page: int, page_size: int
) -> Page[AdminArticle]:
    documents, total = articles.find_admin_page(
        status.value if status else None,
        category.value if category else None,
        (page - 1) * page_size,
        page_size,
    )
    names = articles.find_names(d["same_title_as"] for d in documents if d.get("same_title_as"))
    items = [_admin(d, names) for d in documents]
    return Page(items=items, page=page, page_size=page_size, total=total)


def revise(article_id: str, data: ArticleUpdate, author_id: ObjectId) -> ArticleState:
    """Correct the category, write a summary or fix the headline of a DRAFT or REJECTED item."""
    changes: dict[str, Any] = {"updated_at": utc_now()}
    if data.categories is not None:
        changes["categories"] = [c.value for c in dict.fromkeys(data.categories)]
        changes["review_flag"] = None  # an admin has now decided
    if data.summary is not None:
        changes["admin_summary"] = data.summary
        changes["summary_author_id"] = author_id
    if data.title is not None:
        # The duplicate check reads title_norm, so a corrected headline is checked again.
        title_norm = news_feed.normalize_title(data.title)
        changes["title"] = data.title
        changes["title_norm"] = title_norm
        changes["same_title_as"] = news_import.same_title(
            title_norm, exclude=content_common.parse_id(article_id)
        )
    if len(changes) == 1:
        raise AppError(
            422,
            "VALIDATION_FAILED",
            "Nothing to change.",
            fields=[FieldIssue(path="body", issue="no_changes")],
        )
    allowed = frozenset({ContentStatus.DRAFT.value, ContentStatus.REJECTED.value})
    object_id = content_common.parse_id(article_id)
    saved = articles.guarded_update(object_id, data.expected_revision, allowed, changes)
    if saved is None:
        content_common.load_current(articles, object_id, data.expected_revision, allowed)
        raise content_common.not_found()
    return ArticleState(id=article_id, status=saved["status"], revision=saved["revision"])
