"""M10 catalogue admin (FR-053, D54): admins add and rename subjects, topics and sources.

Codes never change and nothing is deleted, because questions, materials, rubrics, lectures and
attempts point at these records. A new subject joins the syllabus version the others use; a
topic takes its subject's version. Each change is written to the audit log.
"""

from datetime import UTC, datetime
from typing import Any

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.errors import AppError
from app.repositories import audit_events, sources, subjects, topics
from app.schemas.catalogue import (
    CatalogueCreated,
    SourceCreate,
    SourceOut,
    SourceUpdate,
    SubjectCreate,
    SubjectUpdate,
    TopicCreate,
    TopicUpdate,
)
from app.schemas.common import FieldIssue
from app.services.clock import utc_now


def _conflict(what: str, code: str) -> AppError:
    return AppError(
        409,
        "DUPLICATE_CODE",
        f"A {what} with the code {code} already exists.",
        fields=[FieldIssue(path="code", issue="duplicate")],
    )


def _not_found(what: str) -> AppError:
    return AppError(404, "NOT_FOUND", f"{what} not found.")


def _audit(actor_id: ObjectId, action: str, entity: str, entity_id: ObjectId) -> None:
    audit_events.insert(
        {
            "actor_id": actor_id,
            "action": action,
            "entity_type": entity,
            "entity_id": entity_id,
            "revision": None,
            "reason": None,
            "at": utc_now(),
        }
    )


def _syllabus_version() -> str:
    existing = subjects.find_all_ordered()
    if not existing:
        raise AppError(
            422, "VALIDATION_FAILED", "Load the syllabus before adding subjects by hand."
        )
    return existing[0]["syllabus_version"]


def create_subject(body: SubjectCreate, actor_id: ObjectId) -> CatalogueCreated:
    version = _syllabus_version()
    if subjects.find_by_code(body.code, version) is not None:
        raise _conflict("subject", body.code)
    document = {
        **body.model_dump(mode="json"),
        "syllabus_version": version,
        "available_content_count": 0,
    }
    try:
        subject_id = subjects.insert(document)
    except DuplicateKeyError:
        raise _conflict("subject", body.code) from None
    _audit(actor_id, "SUBJECT_CREATED", "SUBJECT", subject_id)
    return CatalogueCreated(id=str(subject_id))


def _changes(body: SubjectUpdate | TopicUpdate | SourceUpdate) -> dict[str, Any]:
    changes = body.model_dump(mode="json", exclude_unset=True)
    if not changes or any(value is None for value in changes.values()):
        raise AppError(422, "VALIDATION_FAILED", "Send at least one field to change.")
    return changes


def update_subject(subject_id: str, body: SubjectUpdate, actor_id: ObjectId) -> None:
    oid = ObjectId(subject_id)
    if not subjects.update(oid, _changes(body)):
        raise _not_found("Subject")
    _audit(actor_id, "SUBJECT_UPDATED", "SUBJECT", oid)


def create_topic(body: TopicCreate, actor_id: ObjectId) -> CatalogueCreated:
    subject = subjects.find_by_id(ObjectId(body.subject_id))
    if subject is None:
        raise _not_found("Subject")
    parent_id = ObjectId(body.parent_id) if body.parent_id else None
    if parent_id is not None:
        parent = topics.find_by_id(parent_id)
        if parent is None or parent["subject_id"] != subject["_id"]:
            raise AppError(
                422,
                "VALIDATION_FAILED",
                "The parent topic must belong to the same subject.",
                fields=[FieldIssue(path="parent_id", issue="wrong_subject")],
            )
    version = subject["syllabus_version"]
    if topics.find_by_code(subject["_id"], body.code, version) is not None:
        raise _conflict("topic", body.code)
    document = {
        "subject_id": subject["_id"],
        "parent_id": parent_id,
        "code": body.code,
        "name": body.name,
        "syllabus_version": version,
        "display_order": body.display_order,
        "available_content_count": 0,
    }
    try:
        topic_id = topics.insert(document)
    except DuplicateKeyError:
        raise _conflict("topic", body.code) from None
    _audit(actor_id, "TOPIC_CREATED", "TOPIC", topic_id)
    return CatalogueCreated(id=str(topic_id))


def update_topic(topic_id: str, body: TopicUpdate, actor_id: ObjectId) -> None:
    oid = ObjectId(topic_id)
    if not topics.update(oid, _changes(body)):
        raise _not_found("Topic")
    _audit(actor_id, "TOPIC_UPDATED", "TOPIC", oid)


def _source_out(document: dict[str, Any]) -> SourceOut:
    accessed = document.get("access_date")
    return SourceOut(
        id=str(document["_id"]),
        publisher=document["publisher"],
        title=document["title"],
        source_kind=document.get("source_kind"),
        access_date=accessed.date() if isinstance(accessed, datetime) else None,
        permission_basis=document.get("permission_basis"),
        url=document.get("url"),
    )


def list_sources() -> list[SourceOut]:
    return [_source_out(document) for document in sources.find_all()]


def create_source(body: SourceCreate, actor_id: ObjectId) -> CatalogueCreated:
    accessed = body.access_date
    document = {
        **body.model_dump(mode="json", exclude={"access_date"}),
        "url": body.url or None,
        "file_hash": None,
        "access_date": datetime(accessed.year, accessed.month, accessed.day, tzinfo=UTC),
        # Naming a reviewer says someone checked the source; adding it is not that check.
        "reviewer_id": None,
    }
    source_id = sources.insert(document)
    _audit(actor_id, "SOURCE_CREATED", "SOURCE", source_id)
    return CatalogueCreated(id=str(source_id))


def update_source(source_id: str, body: SourceUpdate, actor_id: ObjectId) -> None:
    oid = ObjectId(source_id)
    changes = _changes(body)
    if not sources.update(oid, changes):
        raise _not_found("Source")
    _audit(actor_id, "SOURCE_UPDATED", "SOURCE", oid)
