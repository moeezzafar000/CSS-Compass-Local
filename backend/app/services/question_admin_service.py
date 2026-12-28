"""API-29, API-44 to API-46: question versions (M10)."""

from typing import Any

from bson import ObjectId
from pydantic import TypeAdapter, ValidationError

from app.errors import AppError
from app.repositories import question_versions, rubric_versions, sources, subjects, topics
from app.schemas.common import FieldIssue, Page
from app.schemas.content import ContentStatus
from app.schemas.questions import (
    PracticeQuestion,
    QuestionCreate,
    QuestionCreated,
    QuestionDetail,
    QuestionRevised,
    QuestionSummary,
    QuestionType,
    QuestionUpdate,
)
from app.services import content_common, writing_rules
from app.services.clock import utc_now

_OBJECTIVE = frozenset({QuestionType.MCQ.value, QuestionType.SHORT.value})
PREVIEW_LENGTH = 160
# A version under review must be approved or rejected before it can be revised.
REVISABLE = frozenset(s.value for s in ContentStatus if s != ContentStatus.PENDING_REVIEW)
_QUESTION = TypeAdapter(QuestionCreate)
# M06 template drafts: kept on every revision so the review screen still shows the label.
GENERATION_FIELDS = ("generator", "template_id", "template_version", "source_ids")


def _new_draft(
    data: QuestionCreate, question_id: ObjectId, version: int, generated: bool
) -> dict[str, Any]:
    fields = data.model_dump(mode="json")
    rubric_id = fields.get("rubric_version_id")
    now = utc_now()
    if fields.get("past_paper") is None:
        # No empty block: the trends read looks for the field's presence.
        fields.pop("past_paper", None)
    return {
        **fields,
        "question_id": question_id,
        "version": version,
        "subject_id": ObjectId(fields["subject_id"]),
        "topic_ids": [ObjectId(value) for value in fields["topic_ids"]],
        "source_id": ObjectId(fields["source_id"]),
        "options": fields.get("options"),
        "rubric_version_id": ObjectId(rubric_id) if rubric_id else None,
        "word_limit": fields.get("word_limit"),
        # Server-set: how M09 will assess it.
        "assessment_mode": writing_rules.assessment_mode_for(fields["type"]),
        "generated": generated,
        "status": ContentStatus.DRAFT.value,
        "revision": 1,
        "created_at": now,
        "updated_at": now,
    }


def _refuse(status: int, code: str, message: str, path: str, issue: str) -> AppError:
    return AppError(status, code, message, fields=[FieldIssue(path=path, issue=issue)])


def _check_catalogue(question: QuestionCreate) -> None:
    """A past-paper question must name a real subject, topics of that subject and a real source.

    Other questions are not checked here (M10 and M03 tests use bare ids); a past-paper record
    feeds the topic statistics, where a wrong id would silently drop it.
    """
    subject_id = ObjectId(question.subject_id)
    if subjects.find_by_id(subject_id) is None:
        raise _refuse(
            422, "VALIDATION_FAILED", "The subject does not exist.", "subject_id", "unknown"
        )
    wanted = [ObjectId(value) for value in question.topic_ids]
    owners = topics.find_subject_ids(wanted)
    if len(owners) != len(wanted):
        raise _refuse(422, "VALIDATION_FAILED", "A topic does not exist.", "topic_ids", "unknown")
    if any(owner != subject_id for owner in owners.values()):
        message = "Every topic must belong to the question's subject."
        raise _refuse(422, "VALIDATION_FAILED", message, "topic_ids", "wrong_subject")
    if sources.find_by_id(ObjectId(question.source_id)) is None:
        raise _refuse(
            422, "VALIDATION_FAILED", "The source does not exist.", "source_id", "unknown"
        )


def _check_past_paper(question: QuestionCreate, question_id: ObjectId | None) -> None:
    paper = question.past_paper
    if paper is None:
        return
    _check_catalogue(question)
    clash = question_versions.find_past_paper_duplicate(
        ObjectId(question.subject_id), paper.year, paper.question_no, question_id
    )
    if clash is not None:
        message = f"Question {paper.question_no} of the {paper.year} paper is already recorded."
        raise _refuse(409, "DUPLICATE_PAST_PAPER_QUESTION", message, "past_paper", "duplicate")


def create(data: QuestionCreate) -> QuestionCreated:
    _check_past_paper(data, None)
    question_id = ObjectId()
    version_id = question_versions.insert(_new_draft(data, question_id, 1, generated=False))
    return QuestionCreated(
        id=str(version_id),
        question_id=str(question_id),
        version=1,
        status=ContentStatus.DRAFT,
    )


def _editable_fields(document: dict[str, Any]) -> dict[str, Any]:
    """The stored version, in the shape a client would send to API-29."""
    fields = {name: document[name] for name in ("type", "prompt", "max_mark", "key")}
    fields["subject_id"] = str(document["subject_id"])
    fields["source_id"] = str(document["source_id"])
    fields["topic_ids"] = [str(value) for value in document["topic_ids"]]
    # Left out when unset, because some question types do not accept the field at all.
    for name in ("options", "word_limit"):
        if document.get(name) is not None:
            fields[name] = document[name]
    if document.get("rubric_version_id") is not None:
        fields["rubric_version_id"] = str(document["rubric_version_id"])
    # M06 FR-031: the paper a question came from must survive every revision.
    paper = document.get("past_paper")
    if paper is not None:
        fields["past_paper"] = {
            name: paper[name] for name in ("year", "question_no") if name in paper
        }
    return fields


def _validate(fields: dict[str, Any]) -> QuestionCreate:
    try:
        return _QUESTION.validate_python(fields)
    except ValidationError as exc:
        issues = [
            FieldIssue(path=".".join(str(p) for p in e["loc"]), issue=e["type"])
            for e in exc.errors()
        ]
        raise AppError(
            422, "VALIDATION_FAILED", "The request is not valid.", fields=issues
        ) from exc


def require_complete(document: dict[str, Any]) -> None:
    """A template draft starts without a rubric; it cannot go to review until it has one."""
    needs_rubric = document["type"] not in _OBJECTIVE and not document.get("practice_only")
    if needs_rubric and document.get("rubric_version_id") is None:
        issue = FieldIssue(path="rubric_version_id", issue="required")
        raise AppError(
            422,
            "VALIDATION_FAILED",
            "Add a rubric before this question is reviewed.",
            fields=[issue],
        )


def _check_rubric(question: QuestionCreate) -> None:
    """A written question's rubric must exist, be written for the same type and subject."""
    rubric_id = getattr(question, "rubric_version_id", None)  # MCQ and SHORT have none
    if rubric_id is None:
        return
    rubric = rubric_versions.find_by_id(ObjectId(rubric_id))
    path = "rubric_version_id"
    if rubric is None:
        raise _refuse(422, "VALIDATION_FAILED", "The rubric does not exist.", path, "unknown")
    if rubric.get("question_type") != str(question.type):
        message = "The rubric is written for another question type."
        raise _refuse(422, "VALIDATION_FAILED", message, path, "wrong_type")
    if rubric.get("subject_id") != ObjectId(question.subject_id):
        message = "The rubric belongs to another subject."
        raise _refuse(422, "VALIDATION_FAILED", message, path, "wrong_subject")


def _check_practice(document: dict[str, Any]) -> None:
    """D60: an unmarked practice question is checked as what it is (no rubric, no key), with its
    subject, topics and source, instead of being forced through the ordinary question rules."""
    try:
        practice = PracticeQuestion.model_validate(
            {
                **{k: document.get(k) for k in ("type", "prompt", "max_mark", "word_limit")},
                "key": document.get("key") or {},
                "subject_id": str(document["subject_id"]),
                "source_id": str(document["source_id"]),
                "topic_ids": [str(value) for value in document["topic_ids"]],
                "practice_only": True,
                "based_on": document.get("based_on"),
            }
        )
    except ValidationError as exc:
        issues = [
            FieldIssue(path=".".join(str(p) for p in e["loc"]), issue=e["type"])
            for e in exc.errors()
        ]
        raise AppError(
            422, "VALIDATION_FAILED", "The practice question is not valid.", fields=issues
        ) from exc
    _check_catalogue(practice)  # type: ignore[arg-type]


def require_publishable(document: dict[str, Any]) -> None:
    """FR-055 (D55): before review and approval, the stored version is checked again as a whole:
    its type and key (the API-29 rules), real subject, topics of that subject, a real source,
    and a rubric of the same type and subject. Drafts may still use any well-formed id."""
    require_complete(document)
    if document.get("practice_only"):
        _check_practice(document)
        return
    question = _validate(_editable_fields(document))
    _check_catalogue(question)
    _check_rubric(question)


def revise(version_id: str, data: QuestionUpdate) -> QuestionRevised:
    """API-46: write version n+1 as a DRAFT. Version n is never changed."""
    changes = data.model_dump(exclude_unset=True, exclude={"expected_revision"})
    if not changes:
        issue = FieldIssue(path="body", issue="no_changes")
        raise AppError(422, "VALIDATION_FAILED", "Nothing to change.", fields=[issue])
    if "past_paper" in changes and changes["past_paper"] is None:
        message = (
            "A past-paper question cannot be turned into an ordinary one. Withdraw it instead."
        )
        raise _refuse(422, "VALIDATION_FAILED", message, "past_paper", "cannot_be_removed")
    object_id = content_common.parse_id(version_id)
    current = content_common.load_current(
        question_versions, object_id, data.expected_revision, REVISABLE
    )
    if current["version"] != question_versions.latest_version(current["question_id"]):
        raise content_common.superseded()
    if current.get("practice_only"):
        message = "Writing practice questions are changed in their content batch, not here."
        raise _refuse(422, "VALIDATION_FAILED", message, "practice_only", "batch_only")
    question = _validate({**_editable_fields(current), **changes})
    _check_past_paper(question, current["question_id"])
    version = current["version"] + 1
    draft = _new_draft(question, current["question_id"], version, current["generated"])
    draft.update({k: current[k] for k in GENERATION_FIELDS if k in current})
    try:
        new_id = question_versions.insert(draft)
    except question_versions.DuplicateVersionError as exc:
        raise content_common.superseded() from exc
    return QuestionRevised(id=str(new_id), version=version, status=ContentStatus.DRAFT)


def _summary(document: dict[str, Any]) -> QuestionSummary:
    return QuestionSummary(
        id=str(document["_id"]),
        question_id=str(document["question_id"]),
        version=document["version"],
        type=document["type"],
        status=document["status"],
        prompt_preview=document["prompt"][:PREVIEW_LENGTH],
        updated_at=document.get("updated_at"),
        past_paper=document.get("past_paper"),
    )


def _detail(document: dict[str, Any]) -> QuestionDetail:
    ids = ("question_id", "subject_id", "source_id", "rubric_version_id")
    fields = {k: v for k, v in document.items() if k != "_id"}
    fields.update({k: str(fields[k]) for k in ids if fields.get(k) is not None})
    fields["topic_ids"] = [str(value) for value in document["topic_ids"]]
    # The declared mode follows from the type; an older essay or précis stored SEMANTIC (D51).
    fields["assessment_mode"] = writing_rules.assessment_mode_for(document["type"])
    return QuestionDetail(id=str(document["_id"]), **fields)


def list_versions(
    status: ContentStatus | None,
    question_type: QuestionType | None,
    topic_id: str | None,
    page: int,
    page_size: int,
) -> Page[QuestionSummary]:
    documents, total = question_versions.find_page(
        status,
        question_type,
        ObjectId(topic_id) if topic_id else None,
        (page - 1) * page_size,
        page_size,
    )
    items = [_summary(document) for document in documents]
    return Page(items=items, page=page, page_size=page_size, total=total)


def read(version_id: str) -> QuestionDetail:
    document = question_versions.find_by_id(content_common.parse_id(version_id))
    if document is None:
        raise content_common.not_found()
    return _detail(document)
