"""M02 study material for students: API-07 to API-13 and API-39."""

import re
from pathlib import Path
from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import bookmarks, private_files, resources, subjects, topics
from app.schemas.common import Page
from app.schemas.resources import ResourceCard
from app.schemas.study import (
    BookmarkOut,
    BookmarkQuery,
    MaterialDetail,
    MaterialQuery,
    SubjectOut,
    SubjectQuery,
    TopicOut,
    TopicQuery,
)
from app.services import content_common, local_papers, resource_sources
from app.services.clock import utc_now
from app.services.resource_cards import card_fields


def _optional_id(value: str | None) -> ObjectId | None:
    return ObjectId(value) if value else None


def list_subjects(query: SubjectQuery) -> list[SubjectOut]:
    rows = subjects.find_listed(query.group.value if query.group else None)
    return [
        SubjectOut(
            id=str(row["_id"]),
            code=row["code"],
            name=row["name"],
            group=row["group"],
            syllabus_version=row["syllabus_version"],
            available_content_count=row.get("available_content_count", 0),
            display_order=row.get("display_order", 0),
        )
        for row in rows
    ]


def list_topics(query: TopicQuery) -> list[TopicOut]:
    rows = topics.find_listed(_optional_id(query.subject_id), _optional_id(query.parent_id))
    return [
        TopicOut(
            id=str(row["_id"]),
            subject_id=str(row["subject_id"]),
            parent_id=str(row["parent_id"]) if row.get("parent_id") else None,
            code=row["code"],
            name=row["name"],
            available_content_count=row.get("available_content_count", 0),
        )
        for row in rows
    ]


def _cards(documents: list[dict[str, Any]], user_id: ObjectId) -> list[ResourceCard]:
    """Shared cards with the source named and the reader's bookmarks marked."""
    refs = resource_sources.source_refs({document["source_id"] for document in documents})
    marked = bookmarks.bookmarked_among(user_id, [document["_id"] for document in documents])
    return [
        ResourceCard(
            **{
                **card_fields(document),
                "source": refs.get(document["source_id"]),
                "bookmarked": document["_id"] in marked,
            }
        )
        for document in documents
    ]


def _filters(query: MaterialQuery) -> dict[str, Any]:
    filters: dict[str, Any] = {}
    if query.q:
        filters["$text"] = {"$search": query.q}
    if query.subject_id:
        filters["subject_id"] = ObjectId(query.subject_id)
    if query.topic_id:
        filters["topic_ids"] = ObjectId(query.topic_id)
    if query.type:
        filters["type"] = query.type.value
    if query.year:
        filters["year"] = query.year
    return filters


def search(query: MaterialQuery, user_id: ObjectId) -> Page[ResourceCard]:
    """API-09: only PUBLISHED resources, whatever the filters say. `q` searches titles and
    note text (A1.17); drafts, withdrawn and archived material never match."""
    skip = (query.page - 1) * query.page_size
    try:
        documents, total = resources.find_published_page(_filters(query), skip, query.page_size)
    except resources.TextIndexMissingError as exc:
        raise AppError(
            503,
            "DEPENDENCY_UNAVAILABLE",
            "Search is being prepared. Try again in a moment.",
            retryable=True,
        ) from exc
    items = _cards(documents, user_id)
    return Page(items=items, page=query.page, page_size=query.page_size, total=total)


def _published(resource_id: str) -> dict[str, Any]:
    document = resources.find_published(content_common.parse_id(resource_id))
    if document is None:
        raise content_common.not_found()
    return document


def read(resource_id: str, user_id: ObjectId) -> MaterialDetail:
    """API-10. The file key never leaves the server."""
    document = _published(resource_id)
    card = _cards([document], user_id)[0]
    subject = subjects.find_by_id(document["subject_id"])
    topic_names = {row["_id"]: row["name"] for row in topics.find_by_ids(document["topic_ids"])}
    has_file = bool(document.get("file_key"))
    return MaterialDetail(
        **card.model_dump(),
        local_pdf=local_papers.read(document) is not None,
        body_markdown=document.get("body_markdown"),
        video_url=document.get("video_url"),
        canonical_url=document.get("canonical_url"),
        chapters=document.get("chapters") or [],
        downloadable=has_file and resource_sources.cleared_for_download(document["source_id"]),
        revision=document["revision"],
        published_at=document.get("published_at"),
        subject_name=subject["name"] if subject else None,
        topic_names=[topic_names[t] for t in document["topic_ids"] if t in topic_names],
    )


def local_paper(resource_id: str) -> bytes:
    content = local_papers.read(_published(resource_id))
    if not content:
        raise content_common.not_found()
    return content


def file_for_download(resource_id: str) -> tuple[Path, str]:
    """API-11: the stored PDF and a safe download name. 403 when the source is not cleared."""
    document = _published(resource_id)
    file_key = document.get("file_key")
    path = private_files.find_path(file_key) if file_key else None
    if path is None:
        raise content_common.not_found()
    if not resource_sources.cleared_for_download(document["source_id"]):
        raise AppError(403, "FORBIDDEN", "This file is not cleared for download.")
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", document["title"]).strip("-")[:80] or "material"
    return path, f"{name}.pdf"


def add_bookmark(resource_id: str, user_id: ObjectId) -> BookmarkOut:
    """API-12: idempotent. Only a published resource can be bookmarked."""
    document = _published(resource_id)
    saved = bookmarks.add(user_id, document["_id"], utc_now())
    return BookmarkOut(
        resource_id=str(document["_id"]), bookmarked=True, created_at=saved["created_at"]
    )


def remove_bookmark(resource_id: str, user_id: ObjectId) -> None:
    """API-13: 404 only for an id that is not a resource id; removing twice is fine."""
    bookmarks.remove(user_id, content_common.parse_id(resource_id))


def list_bookmarks(query: BookmarkQuery, user_id: ObjectId) -> Page[ResourceCard]:
    """API-39: newest bookmark first. Withdrawn or unpublished resources are left out."""
    saved = bookmarks.find_for_user_newest_first(user_id)
    live = {d["_id"]: d for d in resources.find_published_by_ids([b["resource_id"] for b in saved])}
    ordered = [live[b["resource_id"]] for b in saved if b["resource_id"] in live]
    start = (query.page - 1) * query.page_size
    items = _cards(ordered[start : start + query.page_size], user_id)
    return Page(items=items, page=query.page, page_size=query.page_size, total=len(ordered))
