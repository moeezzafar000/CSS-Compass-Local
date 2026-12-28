"""API-30, API-47 to API-49: rubric versions (M05)."""

import hashlib
import json
from datetime import datetime
from typing import Any

from bson import ObjectId
from pydantic import ValidationError

from app.errors import AppError
from app.repositories import rubric_versions, subjects
from app.schemas.common import FieldIssue, Page
from app.schemas.content import ContentStatus
from app.schemas.rubrics import (
    SEMANTIC_SUBJECT_CODES,
    SEMANTIC_TYPES,
    RubricCreate,
    RubricCreated,
    RubricDetail,
    RubricRevised,
    RubricSummary,
    RubricType,
    RubricUpdate,
)
from app.services import content_common
from app.services.clock import utc_now

# A version under review must be approved or rejected before it can be revised.
REVISABLE = frozenset(s.value for s in ContentStatus if s != ContentStatus.PENDING_REVIEW)


def concepts_hash(question_type: str, concepts: list[dict[str, Any]]) -> str:
    """SHA-256 of what the evaluator encodes or matches. Resource links do not count."""
    basis = [
        {k: concept[k] for k in ("id", "description", "aliases", "weight", "caution_rules")}
        for concept in concepts
    ]
    canonical = json.dumps(
        {"question_type": question_type, "concepts": basis}, sort_keys=True, ensure_ascii=False
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def new_document(
    data: RubricCreate, rubric_id: ObjectId, version: int, now: datetime
) -> dict[str, Any]:
    """The stored DRAFT. The seed script builds its documents with this too."""
    fields = data.model_dump(mode="json")
    return {
        **fields,
        "rubric_id": rubric_id,
        "version": version,
        "subject_id": ObjectId(fields["subject_id"]),
        "source_refs": [ObjectId(value) for value in fields["source_refs"]],
        "concepts": [
            {**c, "resource_ids": [ObjectId(r) for r in c["resource_ids"]]}
            for c in fields["concepts"]
        ],
        "concepts_hash": concepts_hash(fields["question_type"], fields["concepts"]),
        "authorship": "TEAM_WRITTEN",
        "status": ContentStatus.DRAFT.value,
        "revision": 1,
        "approved_by": None,
        "approved_at": None,
        "created_at": now,
        "updated_at": now,
    }


def _check_subject(data: RubricCreate) -> None:
    """Concept rubrics exist only for the pilot subjects (Pakistan and Current Affairs)."""
    subject = subjects.find_by_id(ObjectId(data.subject_id))
    if subject is None:
        issue = "unknown_subject"
    elif data.question_type in SEMANTIC_TYPES and subject["code"] not in SEMANTIC_SUBJECT_CODES:
        issue = "subject_not_in_pilot"
    else:
        return
    raise AppError(
        422,
        "VALIDATION_FAILED",
        "Concept rubrics are only for Pakistan Affairs and Current Affairs.",
        fields=[FieldIssue(path="subject_id", issue=issue)],
    )


# FR-055 mark sums (SRS 4.9.2, D55): the pilot human rubric scores every criterion 0, 1 or 2;
# an essay has five criteria (total 10) and a précis four (total 8).
CRITERION_MAX = 2
PILOT_CRITERIA = {"ESSAY": 5, "PRECIS": 4}


def _refuse_marks(message: str, issue: str) -> AppError:
    return AppError(
        422,
        "VALIDATION_FAILED",
        message,
        fields=[FieldIssue(path="human_criteria", issue=issue)],
    )


def require_publishable(document: dict[str, Any]) -> None:
    """Before review and approval: the criteria must add up to the pilot total, and a semantic
    rubric's concept weights must be positive. Stored rubrics already published are untouched."""
    criteria = document.get("human_criteria") or []
    if any(criterion.get("max") != CRITERION_MAX for criterion in criteria):
        raise _refuse_marks("Every reviewer criterion is scored 0, 1 or 2.", "max_not_2")
    wanted = PILOT_CRITERIA.get(document.get("question_type", ""))
    if wanted is not None and len(criteria) != wanted:
        total = wanted * CRITERION_MAX
        message = f"This rubric needs {wanted} criteria, a total of {total} marks."
        raise _refuse_marks(message, "wrong_total")
    weights = [concept.get("weight") for concept in document.get("concepts") or []]
    if any(not isinstance(w, int | float) or w <= 0 for w in weights):
        issue = FieldIssue(path="concepts", issue="weight_not_positive")
        message = "Every concept needs a positive weight."
        raise AppError(422, "VALIDATION_FAILED", message, fields=[issue])


def create(data: RubricCreate) -> RubricCreated:
    _check_subject(data)
    rubric_id = ObjectId()
    version_id = rubric_versions.insert(new_document(data, rubric_id, 1, utc_now()))
    return RubricCreated(
        id=str(version_id), rubric_id=str(rubric_id), version=1, status=ContentStatus.DRAFT
    )


def _editable_fields(document: dict[str, Any]) -> dict[str, Any]:
    """The stored version, in the shape a client would send to API-30."""
    fields = {
        name: document[name]
        for name in ("question_type", "title", "model_answer", "human_criteria")
    }
    fields["subject_id"] = str(document["subject_id"])
    fields["source_refs"] = [str(value) for value in document["source_refs"]]
    fields["concepts"] = [
        {**c, "resource_ids": [str(r) for r in c.get("resource_ids", [])]}
        for c in document["concepts"]
    ]
    return fields


def _validate(fields: dict[str, Any]) -> RubricCreate:
    try:
        return RubricCreate.model_validate(fields)
    except ValidationError as exc:
        issues = [
            FieldIssue(path=".".join(str(p) for p in e["loc"]), issue=e["type"])
            for e in exc.errors()
        ]
        raise AppError(
            422, "VALIDATION_FAILED", "The request is not valid.", fields=issues
        ) from exc


def revise(version_id: str, data: RubricUpdate) -> RubricRevised:
    """API-49: write version n+1 as a DRAFT. Version n is never changed."""
    changes = data.model_dump(exclude_unset=True, exclude={"expected_revision"})
    if not changes:
        issue = FieldIssue(path="body", issue="no_changes")
        raise AppError(422, "VALIDATION_FAILED", "Nothing to change.", fields=[issue])
    object_id = content_common.parse_id(version_id)
    current = content_common.load_current(
        rubric_versions, object_id, data.expected_revision, REVISABLE
    )
    if current["version"] != rubric_versions.latest_version(current["rubric_id"]):
        raise content_common.superseded("rubric")
    rubric = _validate({**_editable_fields(current), **changes})
    if "subject_id" in changes:
        _check_subject(rubric)
    version = current["version"] + 1
    draft = new_document(rubric, current["rubric_id"], version, utc_now())
    try:
        new_id = rubric_versions.insert(draft)
    except rubric_versions.DuplicateVersionError as exc:
        raise content_common.superseded("rubric") from exc
    return RubricRevised(id=str(new_id), version=version, status=ContentStatus.DRAFT)


def _summary(document: dict[str, Any]) -> RubricSummary:
    return RubricSummary(
        id=str(document["_id"]),
        rubric_id=str(document["rubric_id"]),
        version=document["version"],
        question_type=document["question_type"],
        title=document["title"],
        subject_id=str(document["subject_id"]),
        status=document["status"],
        concept_count=len(document.get("concepts", [])),
        criterion_count=len(document.get("human_criteria", [])),
        updated_at=document.get("updated_at"),
    )


def _detail(document: dict[str, Any]) -> RubricDetail:
    fields = {k: v for k, v in document.items() if k not in ("_id", "seed_set")}
    for name in ("rubric_id", "subject_id", "approved_by"):
        if fields.get(name) is not None:
            fields[name] = str(fields[name])
    fields["source_refs"] = [str(value) for value in document["source_refs"]]
    fields["concepts"] = [
        {**c, "resource_ids": [str(r) for r in c.get("resource_ids", [])]}
        for c in document["concepts"]
    ]
    return RubricDetail(id=str(document["_id"]), **fields)


def list_versions(
    status: ContentStatus | None,
    question_type: RubricType | None,
    subject_id: str | None,
    page: int,
    page_size: int,
) -> Page[RubricSummary]:
    documents, total = rubric_versions.find_page(
        status,
        question_type,
        ObjectId(subject_id) if subject_id else None,
        (page - 1) * page_size,
        page_size,
    )
    items = [_summary(document) for document in documents]
    return Page(items=items, page=page, page_size=page_size, total=total)


def read(version_id: str) -> RubricDetail:
    document = rubric_versions.find_by_id(content_common.parse_id(version_id))
    if document is None:
        raise content_common.not_found()
    return _detail(document)
