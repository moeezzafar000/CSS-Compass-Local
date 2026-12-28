"""Choosing questions for a new attempt and freezing them (M03).

A snapshot is a full copy of the question version (key included) and of its rubric version,
taken at attempt start. Marking (M09/M05) reads only these copies, so later edits to a
question or rubric never change an attempt already started. Shape: docs/modules/M03.md.
"""

import random
from typing import Any

import bson
from bson import ObjectId

from app.errors import AppError
from app.repositories import question_versions, rubric_versions
from app.schemas.attempts import MAX_QUESTIONS, AttemptStart
from app.schemas.common import FieldIssue
from app.services import writing_rules

MAX_SNAPSHOT_BYTES = 4 * 1024 * 1024
# Copied from the question version into the snapshot. `_id` becomes `version_id`.
_QUESTION_FIELDS = (
    "question_id",
    "version",
    "type",
    "prompt",
    "options",
    "subject_id",
    "topic_ids",
    "max_mark",
    "word_limit",
    "assessment_mode",
    "key",
    "source_id",
    "rubric_version_id",
    "practice_only",  # Separate past-paper question pool
    "based_on",
)


def invalid(path: str, issue: str, message: str, code: str = "VALIDATION_FAILED") -> AppError:
    return AppError(422, code, message, fields=[FieldIssue(path=path, issue=issue)])


def _by_question_ids(subject_id: ObjectId, wanted: list[str]) -> list[dict[str, Any]]:
    if len(wanted) > MAX_QUESTIONS:
        raise invalid(
            "question_ids", "too_many", f"At most {MAX_QUESTIONS} questions.", "LIMIT_EXCEEDED"
        )
    ids = [ObjectId(q) for q in wanted]
    found = {
        d["question_id"]: d
        for d in question_versions.find_published_by_question_ids(subject_id, ids)
    }
    if len(found) != len(ids):
        raise invalid(
            "question_ids",
            "question_unavailable",
            "Some questions are not published in this subject.",
        )
    return [found[q] for q in ids]


def _random_pick(start: AttemptStart, subject_id: ObjectId) -> list[dict[str, Any]]:
    topics = [ObjectId(t) for t in start.topic_ids] if start.topic_ids else None
    pool = question_versions.find_published_ids(subject_id, topics)
    if not pool:
        raise invalid("subject_id", "no_published_questions", "No questions to practise yet.")
    chosen = random.sample(pool, min(start.question_count, len(pool)))
    documents = {d["_id"]: d for d in question_versions.find_by_ids(chosen)}
    return [documents[v] for v in chosen if v in documents]


def choose_questions(start: AttemptStart, subject_id: ObjectId) -> list[dict[str, Any]]:
    if start.question_ids:
        return _by_question_ids(subject_id, start.question_ids)
    return _random_pick(start, subject_id)


def _rubric_state(question: dict[str, Any], rubric: dict[str, Any] | None) -> str:
    """Why a question has no usable rubric. M09 treats anything but OK as
    "feedback unavailable" (docs/modules/M05.md), never as a mark of 0."""
    if question.get("rubric_version_id") is None:
        return "NOT_APPLICABLE"
    if rubric is None:
        return "MISSING"
    if rubric.get("status") != "PUBLISHED":
        return "NOT_PUBLISHED"
    if rubric.get("question_type") != question["type"]:
        return "TYPE_MISMATCH"
    return "OK"


def build_snapshots(questions: list[dict[str, Any]]) -> list[dict[str, Any]]:
    rubric_ids = {q["rubric_version_id"] for q in questions if q.get("rubric_version_id")}
    rubrics = {r["_id"]: r for r in rubric_versions.find_by_ids(rubric_ids)}
    snapshots = []
    for question in questions:
        rubric = rubrics.get(question.get("rubric_version_id"))
        state = _rubric_state(question, rubric)
        snapshot = {field: question.get(field) for field in _QUESTION_FIELDS}
        snapshot["version_id"] = question["_id"]
        # BR-05: a new attempt carries the declared mode, also for an older essay or précis
        # version still stored as SEMANTIC (D51).
        snapshot["assessment_mode"] = writing_rules.assessment_mode_for(question["type"])
        snapshot["rubric_state"] = state
        # Only a usable rubric is frozen: M09 must never mark against a draft.
        snapshot["rubric"] = rubric if state == "OK" else None
        snapshots.append(snapshot)
    return snapshots


def check_size(snapshots: list[dict[str, Any]]) -> None:
    if len(bson.encode({"snapshots": snapshots})) > MAX_SNAPSHOT_BYTES:
        raise invalid(
            "question_ids",
            "snapshot_too_large",
            "Too much content for one attempt.",
            "LIMIT_EXCEEDED",
        )
