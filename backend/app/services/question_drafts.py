"""M06 API-31: fill an approved template for one topic and its sources.

The result is a DRAFT question version (generated = true, generator = TEMPLATE) with no
rubric. It cannot be submitted until an admin edits it (API-46) to attach a rubric version
and, if needed, a model answer; it is then reviewed like any other question (FR-035).
"""

from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import question_versions, rubric_versions, sources, topics
from app.schemas.common import FieldIssue
from app.schemas.content import ContentStatus
from app.schemas.question_drafts import DraftCreated, DraftRequest, RubricSuggestion, TemplateOut
from app.services import question_templates, writing_rules
from app.services.clock import utc_now
from app.services.question_templates import GENERATOR_TEMPLATE, QuestionTemplate

MISSING = ["rubric_version_id"]
MAX_SUBTOPICS = 5
MAX_SUGGESTIONS = 5


def _invalid(path: str, issue: str, message: str) -> AppError:
    return AppError(422, "VALIDATION_FAILED", message, fields=[FieldIssue(path=path, issue=issue)])


def list_templates() -> list[TemplateOut]:
    return [
        TemplateOut(
            id=t.id,
            version=t.version,
            type=t.type,
            label=t.label,
            example=t.fill("<topic>", ["<source>"]),
        )
        for t in question_templates.TEMPLATES
    ]


def _template(template_id: str) -> QuestionTemplate:
    template = question_templates.find(template_id)
    if template is None:
        raise _invalid("template_id", "unknown", "This template does not exist.")
    return template


def _source_titles(source_ids: list[str]) -> list[str]:
    ids = [ObjectId(value) for value in source_ids]
    if len(set(ids)) != len(ids):
        raise _invalid("source_ids", "repeated", "A source can be listed once.")
    found = {row["_id"]: row["title"] for row in sources.find_by_ids(ids)}
    if len(found) != len(ids):
        raise _invalid("source_ids", "unknown", "A listed source does not exist.")
    return [found[i] for i in ids]


def _suggest_rubrics(subject_id: ObjectId, question_type: str) -> list[RubricSuggestion]:
    rows, _ = rubric_versions.find_page(
        ContentStatus.PUBLISHED.value, question_type, subject_id, 0, MAX_SUGGESTIONS
    )
    return [RubricSuggestion(id=str(row["_id"]), title=row.get("title", "")) for row in rows]


def generate(request: DraftRequest) -> DraftCreated:
    template = _template(request.template_id)
    topic = topics.find_by_id(ObjectId(request.topic_id))
    if topic is None:
        raise _invalid("topic_id", "unknown", "This topic does not exist.")
    titles = _source_titles(request.source_ids)
    if question_versions.find_template_duplicate(topic["_id"], template.id) is not None:
        raise AppError(
            409,
            "DUPLICATE_DRAFT",
            "A live draft from this template already exists for this topic.",
            fields=[FieldIssue(path="template_id", issue="duplicate")],
        )
    subtopics = topics.find_child_names(topic["_id"], MAX_SUBTOPICS)
    prompt = template.fill(topic["name"], titles, subtopics)
    question_id, now = ObjectId(), utc_now()
    document: dict[str, Any] = {
        "question_id": question_id,
        "version": 1,
        "type": template.type,
        "prompt": prompt,
        "subject_id": topic["subject_id"],
        "topic_ids": [topic["_id"]],
        "source_id": ObjectId(request.source_ids[0]),
        "source_ids": [ObjectId(value) for value in request.source_ids],
        "options": None,
        "key": {},
        "rubric_version_id": None,  # an admin attaches one before submitting
        "max_mark": template.max_mark,
        "word_limit": None,
        "assessment_mode": writing_rules.assessment_mode_for(template.type),
        "generated": True,
        "generator": GENERATOR_TEMPLATE,
        "template_id": template.id,
        "template_version": template.version,
        "status": ContentStatus.DRAFT.value,
        "revision": 1,
        "created_at": now,
        "updated_at": now,
    }
    version_id = question_versions.insert(document)
    return DraftCreated(
        id=str(version_id),
        question_id=str(question_id),
        version=1,
        status=ContentStatus.DRAFT,
        generator=GENERATOR_TEMPLATE,
        template_id=template.id,
        prompt=prompt,
        missing=MISSING,
        suggested_rubrics=_suggest_rubrics(topic["subject_id"], template.type),
    )
