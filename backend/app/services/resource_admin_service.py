"""API-26 and API-27: resource drafts (M10 writes into M02's collection)."""

from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import resources
from app.schemas.common import FieldIssue, Page
from app.schemas.content import ContentStatus, ContentType, ReviewDecision, ReviewRequest
from app.schemas.resources import (
    AdminMaterialCard,
    AdminMaterialDetail,
    MaterialCreate,
    MaterialState,
    MaterialUpdate,
    ResourceType,
    WithdrawRequest,
)
from app.services import content_common, content_workflow, file_service, youtube
from app.services.clock import utc_now
from app.services.resource_cards import card_fields

EDITABLE = frozenset({ContentStatus.DRAFT.value, ContentStatus.REJECTED.value})


def _video_issues(document: dict[str, Any]) -> list[FieldIssue]:
    """M13: a lecture is a YouTube link, never an uploaded or downloaded video file."""
    issues = []
    if not document.get("video_url"):
        issues.append(FieldIssue(path="video_url", issue="required"))
    elif youtube.video_id(str(document["video_url"])) is None:
        issues.append(FieldIssue(path="video_url", issue="not_a_youtube_link"))
    if document.get("file_key"):
        issues.append(FieldIssue(path="file_key", issue="not_allowed_for_type"))
    return issues


def _video_or_article_issues(document: dict[str, Any]) -> list[FieldIssue]:
    """M07 (Abdul Moiz) adds the deeper ARTICLE rules here. VIDEO rules are M13's."""
    if document["type"] == ResourceType.VIDEO:
        return _video_issues(document)
    if document["type"] == ResourceType.ARTICLE and not document.get("canonical_url"):
        return [FieldIssue(path="canonical_url", issue="required")]
    return []


def _content_issues(document: dict[str, Any]) -> list[FieldIssue]:
    if document["type"] in (ResourceType.VIDEO, ResourceType.ARTICLE):
        return _video_or_article_issues(document)
    issues = []
    if document["type"] == ResourceType.PAPER and document.get("year") is None:
        # FR-007: papers are browsed by year, so a paper without one could never be found.
        issues.append(FieldIssue(path="year", issue="required_for_paper"))
    if not document.get("file_key") and not document.get("body_markdown"):
        issues.append(FieldIssue(path="body_markdown", issue="file_or_body_required"))
    if document.get("video_url"):
        issues.append(FieldIssue(path="video_url", issue="not_allowed_for_type"))
    return issues


def _type_issues(document: dict[str, Any]) -> list[FieldIssue]:
    issues = _content_issues(document)
    if document.get("chapters") and document["type"] != ResourceType.BOOK:
        # FR-062: chapter details belong to a book record.
        issues.append(FieldIssue(path="chapters", issue="not_allowed_for_type"))
    return issues


def type_issues(document: dict[str, Any]) -> list[FieldIssue]:
    """The content rules for the resource's type. The import script applies the same rules."""
    return _type_issues(document)


def _validate(document: dict[str, Any]) -> None:
    issues = _type_issues(document)
    file_key = document.get("file_key")
    if file_key and not file_service.file_exists(file_key):
        issues.append(FieldIssue(path="file_key", issue="unknown_file"))
    if issues:
        raise AppError(422, "VALIDATION_FAILED", "The request is not valid.", fields=issues)


def _with_object_ids(fields: dict[str, Any]) -> dict[str, Any]:
    converted = dict(fields)
    for name in ("subject_id", "source_id"):
        if name in converted:
            converted[name] = ObjectId(converted[name])
    if "topic_ids" in converted:
        converted["topic_ids"] = [ObjectId(value) for value in converted["topic_ids"]]
    return converted


def _state(resource_id: ObjectId, document: dict[str, Any]) -> MaterialState:
    return MaterialState(
        id=str(resource_id), revision=document["revision"], status=document["status"]
    )


def _file_text(file_key: str | None) -> str | None:
    """Server-set, never from the client: the words read from the attached PDF (M02)."""
    return file_service.file_text(file_key)


def create(data: MaterialCreate) -> MaterialState:
    document = data.model_dump(mode="json")
    _validate(document)
    for name in ("author", "chapters"):
        if document.get(name) is None:
            document.pop(name, None)  # a record without them keeps its earlier shape
    document = {
        **_with_object_ids(document),
        "status": ContentStatus.DRAFT.value,
        "revision": 1,
        "reviewer_id": None,
        "published_at": None,
        "updated_at": utc_now(),
    }
    if file_text := _file_text(document.get("file_key")):
        document["file_text"] = file_text
    return _state(resources.insert(document), document)


def revise(resource_id: str, data: MaterialUpdate) -> MaterialState:
    """Edit a DRAFT or REJECTED resource. A rejected one goes back to DRAFT."""
    changes = data.model_dump(mode="json", exclude_unset=True, exclude={"expected_revision"})
    if not changes:
        issue = FieldIssue(path="body", issue="no_changes")
        raise AppError(422, "VALIDATION_FAILED", "Nothing to change.", fields=[issue])
    object_id = content_common.parse_id(resource_id)
    current = content_common.load_current(resources, object_id, data.expected_revision, EDITABLE)
    _validate({**current, **changes})
    update = {
        **_with_object_ids(changes),
        "status": ContentStatus.DRAFT.value,
        "updated_at": utc_now(),
    }
    if "file_key" in changes:  # the text always follows the file that is attached now
        update["file_text"] = _file_text(changes["file_key"])
    saved = resources.guarded_update(object_id, data.expected_revision, EDITABLE, update)
    if saved is None:  # changed between the read and the write
        content_common.load_current(resources, object_id, data.expected_revision, EDITABLE)
        raise content_common.not_found()
    return _state(object_id, saved)


def _card(document: dict[str, Any]) -> AdminMaterialCard:
    return AdminMaterialCard(
        **card_fields(document),
        source_id=str(document["source_id"]),
        status=document["status"],
        revision=document["revision"],
        updated_at=document["updated_at"],
    )


def list_materials(
    status: ContentStatus | None, resource_type: ResourceType | None, page: int, page_size: int, q: str=""
) -> Page[AdminMaterialCard]:
    documents, total = resources.find_admin_page(
        status, resource_type, (page - 1) * page_size, page_size,q
    )
    items = [_card(document) for document in documents]
    return Page(items=items, page=page, page_size=page_size, total=total)


def read(resource_id: str) -> AdminMaterialDetail:
    """API-54: every status. The file itself stays private; `has_file` says it exists."""
    document = resources.find_by_id(content_common.parse_id(resource_id))
    if document is None:
        raise content_common.not_found()
    return AdminMaterialDetail(
        **_card(document).model_dump(),
        body_markdown=document.get("body_markdown"),
        video_url=document.get("video_url"),
        canonical_url=document.get("canonical_url"),
        chapters=document.get("chapters") or [],
    )


def withdraw(resource_id: str, data: WithdrawRequest, actor_id: ObjectId) -> None:
    """API-43: the same transition and audit trail as API-32 WITHDRAW."""
    request = ReviewRequest(
        decision=ReviewDecision.WITHDRAW,
        expected_revision=data.expected_revision,
        reason=data.reason,
    )
    content_workflow.review(ContentType.RESOURCE, resource_id, request, actor_id)
