"""A1.19 (FR-064, M04 with M11): keep a versioned record of why each recommendation was made.

Every answer of GET /me/recommendations is stored (`recommendation_snapshots`) so that
reopening it later explains the recommendation as it was made, however the student's history,
the resources or the rule change afterwards.

What a record holds, per suggestion: reason type (WEAK_TOPIC, NOT_PRACTISED, TYPE_WEAKNESS),
topic, the rule's own numbers (sample count, label, smoothed score, rank score, focus question
type), references to the marked answers that counted (attempt id, result revision, question
id), and each resource with its rank inputs and revision. At the top: the owner, the time, the
rule version, the filters and whether it was a cold start. It holds **no answer text and no
marks**, only references: the answers stay in `attempts` and `evaluations` (no private text is
duplicated) and are deleted with the account like everything else (`private_records`).

Reading a record never recalculates. The numbers are the stored ones. Only two things are read
live: names (topic and subject) and whether each resource is still published. A resource that
has been withdrawn since is shown as unavailable, with no title and no link.

The same answer twice is one record: it is identified by a fingerprint of its content, so a
student who reloads the page does not add rows, and the record keeps the time it was first made.
An answer with no suggestions is not stored (there is nothing to explain). If storing fails,
the suggestions are still returned, with no record id, and the failure is logged without content.
"""

import hashlib
import json
import logging
from datetime import datetime
from typing import Any

from bson import ObjectId
from pymongo.errors import PyMongoError

from app.errors import AppError
from app.repositories import recommendation_snapshots, resources, subjects
from app.repositories import topics as topics_repo
from app.schemas.common import Page
from app.schemas.recommendations import (
    EvidenceRef,
    RankInputs,
    RecommendationQuery,
    RecommendationRecord,
    RecommendationsOut,
    RecordedConceptReview,
    RecordedItem,
    RecordedResource,
    RecordPage,
    RecordScope,
    RecordSummary,
)
from app.services import content_common, evidence, recommendations
from app.services.clock import utc_now

logger = logging.getLogger(__name__)

# 2: adds `concept_reviews`, the "Review this concept" suggestions (D40). A version-1 record
# has none and reads with an empty list.
SCHEMA_VERSION = 2


def method_constants() -> dict[str, Any]:
    """The constants the rule used, stored so a record names the exact method (A1.19)."""
    return {
        "rule_version": recommendations.RULE_VERSION,
        "weights": {
            "need": recommendations.W_NEED,
            "type_match": recommendations.W_TYPE,
            "not_opened": recommendations.W_UNOPENED,
        },
        "window": evidence.WINDOW,
        "min_evidence": evidence.MIN_EVIDENCE,
        "neutral": evidence.NEUTRAL,
        "needs_practice_below": evidence.NEEDS_PRACTICE_BELOW,
        "strong_from": evidence.STRONG_FROM,
        "max_resources": recommendations.MAX_RESOURCES,
        "max_per_topic": recommendations.MAX_PER_TOPIC,
    }


def _scope(query: RecommendationQuery) -> dict[str, Any]:
    return {
        "subject_id": query.subject_id,
        "question_type": query.question_type.value if query.question_type else None,
        "from": query.from_,
        "to": query.to,
    }


def _stored_item(position: int, item: Any) -> dict[str, Any]:
    return {
        "position": position,
        "topic_id": item.topic_id,
        "subject_id": item.subject_id,
        "reason": item.reason.value,
        "label": item.label.value if item.label else None,
        "method": item.method.value if item.method else None,
        "evidence_count": item.evidence_count,
        "smoothed_score": item.smoothed_score,
        "s_rank": item.s_rank,
        "focus_question_type": item.focus_question_type.value if item.focus_question_type else None,
        "practice": item.practice.model_dump(),
        "evidence": [ref.model_dump() for ref in item.evidence],
        "resources": [
            {
                "resource_id": resource.id,
                "type": resource.type,
                "revision": resource.revision,
                "rank": resource.rank,
                "inputs": resource.inputs.model_dump() if resource.inputs else None,
            }
            for resource in item.resources
        ],
    }


def _stored_review(position: int, review: Any) -> dict[str, Any]:
    """A concept review by reference: no answer text, no prompt, no mark."""
    return {
        "position": position,
        "reason": review.reason.value,
        "question_id": review.question_id,
        "subject_id": review.subject_id,
        "concept_id": review.concept_id,
        "concept_description": review.concept_description,
        "attempt_id": review.attempt_id,
        "evaluation_revision": review.evaluation_revision,
        "resources": [
            {"resource_id": r.id, "type": r.type, "revision": r.revision} for r in review.resources
        ],
    }


def content_of(query: RecommendationQuery, out: RecommendationsOut) -> dict[str, Any]:
    """Everything that makes this answer this answer, apart from who and when."""
    return {
        "schema_version": SCHEMA_VERSION,
        "method": method_constants(),
        "scope": _scope(query),
        "cold_start": out.cold_start,
        "message": out.message,
        "items": [_stored_item(i, item) for i, item in enumerate(out.items, start=1)],
        "concept_reviews": [
            _stored_review(i, review) for i, review in enumerate(out.concept_reviews, start=1)
        ],
    }


def fingerprint(content: dict[str, Any]) -> str:
    """A hash of the content, so the same answer is stored once."""
    text = json.dumps(
        content, sort_keys=True, default=lambda v: v.isoformat(), separators=(",", ":")
    )
    return hashlib.sha256(text.encode()).hexdigest()


def record(
    user_id: ObjectId, query: RecommendationQuery, out: RecommendationsOut, now: datetime
) -> RecommendationsOut:
    """Store `out` (once) and say where. Never raises: a failed store leaves the id null."""
    if not out.items and not out.concept_reviews:
        return out
    content = content_of(query, out)
    try:
        stored = recommendation_snapshots.store_once(
            user_id,
            fingerprint(content),
            {
                **content,
                "fingerprint": fingerprint(content),
                "created_at": now,
                "rule_version": recommendations.RULE_VERSION,
            },
        )
    except (PyMongoError, RuntimeError) as exc:
        logger.error("Recommendation record not stored: %s", type(exc).__name__)
        return out
    return out.model_copy(
        update={"snapshot_id": str(stored["_id"]), "recorded_at": stored["created_at"]}
    )


def recommend(user_id: ObjectId, query: RecommendationQuery) -> RecommendationsOut:
    """API-20: the recommendations, with the id of their stored record."""
    out = recommendations.build_for_user(user_id, query)
    return record(user_id, query, out, utc_now())


# ---- reading --------------------------------------------------------------------------------


def _scope_out(stored: dict[str, Any]) -> RecordScope:
    scope = stored.get("scope") or {}
    return RecordScope(
        subject_id=scope.get("subject_id"),
        question_type=scope.get("question_type"),
        from_=scope.get("from"),
        to=scope.get("to"),
    )


def _names(
    items: list[dict[str, Any]], *, topics: bool = True
) -> tuple[dict[str, str], dict[str, str]]:
    topic_ids = [ObjectId(i["topic_id"]) for i in items] if topics else []
    subject_ids = {ObjectId(i["subject_id"]) for i in items}
    topic_names = (
        {str(r["_id"]): r["name"] for r in topics_repo.find_by_ids(topic_ids)} if topic_ids else {}
    )
    subject_names = {str(r["_id"]): r["name"] for r in subjects.find_by_ids_ordered(subject_ids)}
    return topic_names, subject_names


def _published(items: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """`items` may hold topic suggestions and concept reviews: both list `resources`."""
    ids = {ObjectId(r["resource_id"]) for item in items for r in item["resources"]}
    return {str(doc["_id"]): doc for doc in resources.find_published_by_ids(ids)} if ids else {}


def _resource_out(stored: dict[str, Any], live: dict[str, Any] | None) -> RecordedResource:
    revision = stored.get("revision")
    inputs = stored.get("inputs")
    return RecordedResource(
        resource_id=stored["resource_id"],
        type=stored["type"],
        revision=revision,
        rank=stored.get("rank"),
        inputs=RankInputs(**inputs) if inputs else None,
        available=live is not None,
        # A withdrawn or unpublished resource keeps no title and no link here.
        title=live["title"] if live is not None else None,
        changed=live is not None and revision is not None and live.get("revision") != revision,
    )


def _item_out(
    stored: dict[str, Any],
    live: dict[str, dict[str, Any]],
    topic_names: dict[str, str],
    subject_names: dict[str, str],
) -> RecordedItem:
    return RecordedItem(
        position=stored["position"],
        topic_id=stored["topic_id"],
        topic_name=topic_names.get(stored["topic_id"]),
        subject_id=stored["subject_id"],
        subject_name=subject_names.get(stored["subject_id"]),
        reason=stored["reason"],
        label=stored.get("label"),
        method=stored.get("method"),
        evidence_count=stored["evidence_count"],
        smoothed_score=stored.get("smoothed_score"),
        s_rank=stored["s_rank"],
        focus_question_type=stored.get("focus_question_type"),
        practice=stored["practice"],
        evidence=[EvidenceRef(**ref) for ref in stored.get("evidence") or []],
        resources=[_resource_out(r, live.get(r["resource_id"])) for r in stored["resources"]],
    )


def _review_out(
    stored: dict[str, Any], live: dict[str, dict[str, Any]], subject_names: dict[str, str]
) -> RecordedConceptReview:
    return RecordedConceptReview(
        position=stored["position"],
        reason=stored["reason"],
        question_id=stored["question_id"],
        subject_id=stored["subject_id"],
        subject_name=subject_names.get(stored["subject_id"]),
        concept_id=stored["concept_id"],
        concept_description=stored.get("concept_description"),
        attempt_id=stored["attempt_id"],
        evaluation_revision=stored["evaluation_revision"],
        resources=[
            _resource_out({**r, "rank": None, "inputs": None}, live.get(r["resource_id"]))
            for r in stored["resources"]
        ],
    )


def read_record(user_id: ObjectId, record_id: str) -> RecommendationRecord:
    """One of the signed-in student's records. Another student's id is a 404, like a missing one."""
    stored = recommendation_snapshots.find_owned(user_id, content_common.parse_id(record_id))
    if stored is None:
        raise AppError(404, "NOT_FOUND", "The recommendation record was not found.")
    reviews = stored.get("concept_reviews") or []
    topic_names, subject_names = _names(stored["items"])
    subject_names = {**_names(reviews, topics=False)[1], **subject_names}
    live = _published([*stored["items"], *reviews])
    return RecommendationRecord(
        id=str(stored["_id"]),
        created_at=stored["created_at"],
        rule_version=stored["rule_version"],
        schema_version=stored.get("schema_version", SCHEMA_VERSION),
        cold_start=stored["cold_start"],
        message=stored["message"],
        scope=_scope_out(stored),
        items=[_item_out(i, live, topic_names, subject_names) for i in stored["items"]],
        concept_reviews=[_review_out(r, live, subject_names) for r in reviews],
    )


def list_records(user_id: ObjectId, page: int, page_size: int) -> RecordPage:
    rows, total = recommendation_snapshots.find_page(user_id, (page - 1) * page_size, page_size)
    items = [
        RecordSummary(
            id=str(row["_id"]),
            created_at=row["created_at"],
            rule_version=row["rule_version"],
            cold_start=row["cold_start"],
            message=row["message"],
            scope=_scope_out(row),
            suggestions=row["suggestions"],
        )
        for row in rows
    ]
    return Page(items=items, page=page, page_size=page_size, total=total)
