"""API-32: DRAFT -> PENDING_REVIEW -> PUBLISHED / REJECTED, PUBLISHED -> WITHDRAWN,
and WITHDRAWN -> DRAFT (restore).

Questions and rubrics have versions: an older version cannot be submitted or approved once a
newer one exists. Approving a question withdraws its older published versions. Approving a
rubric does not: questions point at one exact rubric version, so every published rubric
version stays usable until someone withdraws it.
"""

from datetime import datetime
from typing import Any

from bson import ObjectId

from app.repositories import (
    articles,
    audit_events,
    catalogue_counts,
    question_versions,
    resources,
    rubric_versions,
)
from app.schemas.content import (
    ContentStatus,
    ContentType,
    ReviewDecision,
    ReviewRequest,
    ReviewResponse,
)
from app.services import (
    content_common,
    news_admin,
    question_admin_service,
    resource_sources,
    rubric_admin_service,
)
from app.services.clock import utc_now

# decision -> (status it must be in, status it moves to)
TRANSITIONS = {
    ReviewDecision.SUBMIT: (ContentStatus.DRAFT, ContentStatus.PENDING_REVIEW),
    ReviewDecision.APPROVE: (ContentStatus.PENDING_REVIEW, ContentStatus.PUBLISHED),
    ReviewDecision.REJECT: (ContentStatus.PENDING_REVIEW, ContentStatus.REJECTED),
    ReviewDecision.WITHDRAW: (ContentStatus.PUBLISHED, ContentStatus.WITHDRAWN),
    # BR-02: withdrawal is reversible. Restoring gives back an unpublished DRAFT, so the item
    # must be submitted and approved again (with every approval check) before students see it.
    ReviewDecision.RESTORE: (ContentStatus.WITHDRAWN, ContentStatus.DRAFT),
}

_REPOSITORIES = {
    ContentType.RESOURCE: resources,
    ContentType.QUESTION: question_versions,
    ContentType.RUBRIC: rubric_versions,
    ContentType.ARTICLE: articles,
}
# Versioned content: the field that groups the versions of one item.
_FAMILY = {ContentType.QUESTION: "question_id", ContentType.RUBRIC: "rubric_id"}


def _changes(
    content_type: ContentType, decision: ReviewDecision, reviewer_id: ObjectId, now: datetime
) -> dict[str, Any]:
    changes: dict[str, Any] = {"status": TRANSITIONS[decision][1].value, "updated_at": now}
    if content_type == ContentType.RESOURCE and decision == ReviewDecision.APPROVE:
        changes.update(reviewer_id=reviewer_id, published_at=now)
    if content_type == ContentType.RESOURCE and decision == ReviewDecision.RESTORE:
        changes.update(reviewer_id=None, published_at=None)  # a draft again until re-approved
    if content_type == ContentType.ARTICLE and decision == ReviewDecision.APPROVE:
        changes.update(reviewer_id=reviewer_id, reviewed_at=now)
    if content_type == ContentType.RUBRIC and decision == ReviewDecision.APPROVE:
        changes.update(approved_by=reviewer_id, approved_at=now)
    return changes


def _record(
    actor_id: ObjectId,
    action: ReviewDecision,
    content_type: ContentType,
    document: dict[str, Any],
    reason: str | None,
    now: datetime,
) -> None:
    # Written after the change: without transactions, a crash in between loses this line.
    audit_events.insert(
        {
            "actor_id": actor_id,
            "action": action.value,
            "entity_type": content_type.value,
            "entity_id": document["_id"],
            "revision": document["revision"],
            "reason": reason,
            "at": now,
        }
    )


def _refuse_superseded(content_type: ContentType, document: dict[str, Any]) -> None:
    """An older draft must not be able to replace a newer version."""
    repository = _REPOSITORIES[content_type]
    if document["version"] < repository.latest_version(document[_FAMILY[content_type]]):
        raise content_common.superseded(content_type.value)


def _withdraw_older(approved: dict[str, Any], actor_id: ObjectId, now: datetime) -> None:
    """Keep one published version per question.

    These are separate writes: a crash part-way can leave an older version published,
    so readers should still prefer the highest published version.
    """
    reason = f"superseded by version {approved['version']}"
    changes = {"status": ContentStatus.WITHDRAWN.value, "updated_at": now}
    older = question_versions.find_published_before(approved["question_id"], approved["version"])
    for document in older:
        withdrawn = question_versions.guarded_update(
            document["_id"], document["revision"], [ContentStatus.PUBLISHED.value], changes
        )
        if withdrawn:  # otherwise someone else has already moved it
            _record(actor_id, ReviewDecision.WITHDRAW, ContentType.QUESTION, withdrawn, reason, now)


def review(
    content_type: ContentType, item_id: str, data: ReviewRequest, actor_id: ObjectId
) -> ReviewResponse:
    repository = _REPOSITORIES.get(content_type)
    if repository is None:
        raise content_common.not_found()
    object_id = content_common.parse_id(item_id)
    allowed = frozenset({TRANSITIONS[data.decision][0].value})
    is_versioned = content_type in _FAMILY
    if is_versioned and data.decision in (ReviewDecision.SUBMIT, ReviewDecision.APPROVE):
        current = content_common.load_current(
            repository, object_id, data.expected_revision, allowed
        )
        _refuse_superseded(content_type, current)
        if content_type == ContentType.QUESTION:
            question_admin_service.require_publishable(current)
        if content_type == ContentType.RUBRIC:
            rubric_admin_service.require_publishable(current)
    if content_type == ContentType.ARTICLE and data.decision in (
        ReviewDecision.SUBMIT,
        ReviewDecision.APPROVE,
    ):
        news_admin.require_publishable(
            content_common.load_current(repository, object_id, data.expected_revision, allowed)
        )
    if content_type == ContentType.RESOURCE and data.decision == ReviewDecision.APPROVE:
        resource_sources.require_source(
            content_common.load_current(repository, object_id, data.expected_revision, allowed)
        )
    now = utc_now()
    changes = _changes(content_type, data.decision, actor_id, now)
    saved = repository.guarded_update(object_id, data.expected_revision, allowed, changes)
    if saved is None:
        content_common.load_current(repository, object_id, data.expected_revision, allowed)
        raise content_common.not_found()
    _record(actor_id, data.decision, content_type, saved, data.reason, now)
    if content_type == ContentType.QUESTION and data.decision == ReviewDecision.APPROVE:
        _withdraw_older(saved, actor_id, now)
    if content_type in (ContentType.RESOURCE, ContentType.QUESTION) and data.decision in (
        ReviewDecision.APPROVE,
        ReviewDecision.WITHDRAW,
    ):
        catalogue_counts.refresh(saved["subject_id"], saved.get("topic_ids") or [])
    return ReviewResponse(id=item_id, status=saved["status"], revision=saved["revision"])
