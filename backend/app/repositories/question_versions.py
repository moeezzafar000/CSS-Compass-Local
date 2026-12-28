"""The `question_versions` collection (M10)."""

from collections.abc import Iterable
from functools import lru_cache
from typing import Any

from bson import ObjectId
from pymongo import ASCENDING, DESCENDING
from pymongo.collection import Collection
from pymongo.errors import DuplicateKeyError

from app.db import get_db
from app.repositories import _guarded, _paging


class DuplicateVersionError(Exception):
    pass


def _questions() -> Collection:
    return get_db()["question_versions"]


@lru_cache
def ensure_indexes() -> None:
    """Runs once per process. A failure is not cached, so the next call retries."""
    _questions().create_index([("question_id", ASCENDING), ("version", ASCENDING)], unique=True)
    _questions().create_index([("status", ASCENDING), ("subject_id", ASCENDING), ("type", 1)])
    _questions().create_index([("topic_ids", ASCENDING), ("status", ASCENDING)])


def insert(document: dict[str, Any]) -> ObjectId:
    # The unique {question_id, version} index is what stops two revisions both winning.
    ensure_indexes()
    try:
        return _questions().insert_one(dict(document)).inserted_id
    except DuplicateKeyError as exc:
        raise DuplicateVersionError from exc


def find_by_id(version_id: ObjectId) -> dict[str, Any] | None:
    return _questions().find_one({"_id": version_id})


def guarded_update(
    version_id: ObjectId,
    expected_revision: int,
    allowed_statuses: Iterable[str],
    changes: dict[str, Any],
) -> dict[str, Any] | None:
    return _guarded.update(_questions(), version_id, expected_revision, allowed_statuses, changes)


def find_page(
    status: str | None,
    question_type: str | None,
    topic_id: ObjectId | None,
    skip: int,
    limit: int,
) -> tuple[list[dict[str, Any]], int]:
    filters = (("status", status), ("type", question_type), ("topic_ids", topic_id))
    query = {k: v for k, v in filters if v is not None}
    return _paging.find_page(_questions(), query, skip, limit)


def latest_version(question_id: ObjectId) -> int:
    newest = _questions().find_one(
        {"question_id": question_id}, {"version": 1}, sort=[("version", DESCENDING)]
    )
    return newest["version"] if newest else 0


def find_published_before(question_id: ObjectId, version: int) -> list[dict[str, Any]]:
    query = {"question_id": question_id, "version": {"$lt": version}, "status": "PUBLISHED"}
    return list(_questions().find(query, {"revision": 1}))


# M03 practice reads (added by M03; M10 owns this file). Only PUBLISHED versions: approving a
# new version withdraws the old one, so there is at most one PUBLISHED version per question.


# D60: unmarked writing practice is reached only through its own list. It is left out of random
# practice, the mock papers and the question counts, so it never mixes with marked questions.
NOT_PRACTICE_ONLY = {"practice_only": {"$ne": True}}


def find_published_ids(subject_id: ObjectId, topic_ids: list[ObjectId] | None) -> list[ObjectId]:
    """Version ids of every published question in the subject (and any of the topics)."""
    query: dict[str, Any] = {"status": "PUBLISHED", "subject_id": subject_id, **NOT_PRACTICE_ONLY}
    if topic_ids:
        query["topic_ids"] = {"$in": topic_ids}
    return [d["_id"] for d in _questions().find(query, {"_id": 1}).sort("_id", ASCENDING)]


def published_question_ids_by_subject(
    subject_ids: list[ObjectId],
) -> dict[ObjectId, set[ObjectId]]:
    """M01 FR-004: distinct published questions per subject (the catalogue denominator)."""
    pipeline: list[dict[str, Any]] = [
        {
            "$match": {
                "status": "PUBLISHED",
                "subject_id": {"$in": subject_ids},
                **NOT_PRACTICE_ONLY,
            }
        },
        {"$group": {"_id": "$subject_id", "question_ids": {"$addToSet": "$question_id"}}},
    ]
    return {row["_id"]: set(row["question_ids"]) for row in _questions().aggregate(pipeline)}


def find_published_by_question_ids(
    subject_id: ObjectId, question_ids: list[ObjectId]
) -> list[dict[str, Any]]:
    query = {"status": "PUBLISHED", "subject_id": subject_id, "question_id": {"$in": question_ids}}
    return list(_questions().find(query))


def find_published_outline(subject_id: ObjectId) -> list[dict[str, Any]]:
    """T5 mock papers: every published question of the subject, without text or key.
    Uses the {status, subject_id, type} index prefix."""
    projection = {"question_id": 1, "version": 1, "type": 1, "topic_ids": 1, "max_mark": 1}
    query = {"status": "PUBLISHED", "subject_id": subject_id, **NOT_PRACTICE_ONLY}
    return list(_questions().find(query, projection).sort("_id", ASCENDING))


def find_by_ids(version_ids: list[ObjectId]) -> list[dict[str, Any]]:
    return list(_questions().find({"_id": {"$in": version_ids}}))


# A version in one of these states still holds its paper and question number. REJECTED and
# WITHDRAWN ones do not, so a number can be transcribed again.
_OCCUPYING = ["DRAFT", "PENDING_REVIEW", "PUBLISHED"]


def find_past_paper_duplicate(
    subject_id: ObjectId, year: int, question_no: int, question_id: ObjectId | None
) -> dict[str, Any] | None:
    """M06: another question of the same subject that already uses this paper and number.

    Uses the {status, subject_id, type} index prefix; a subject has a few hundred at most.
    """
    query: dict[str, Any] = {
        "status": {"$in": _OCCUPYING},
        "subject_id": subject_id,
        "past_paper.year": year,
        "past_paper.question_no": question_no,
    }
    if question_id is not None:
        query["question_id"] = {"$ne": question_id}
    return _questions().find_one(query, {"question_id": 1})


def find_template_duplicate(topic_id: ObjectId, template_id: str) -> dict[str, Any] | None:
    """M06: a live (not rejected or withdrawn) template draft for this topic and template.

    Uses the {status, subject_id, type} index prefix; template drafts are a handful.
    """
    query = {
        "status": {"$in": _OCCUPYING},
        "generated": True,
        "template_id": template_id,
        "topic_ids": topic_id,
    }
    return _questions().find_one(query, {"question_id": 1})


def find_past_paper_questions(
    subject_id: ObjectId, from_year: int | None, to_year: int | None
) -> list[dict[str, Any]]:
    """M06: PUBLISHED questions of one subject that carry a whole-number past-paper year.

    Uses the {status, subject_id, type} index prefix. A subject has a few hundred at most.
    A block with a missing or non-numeric year (older, unchecked imports) is skipped. Made-up
    placeholder questions (`seed_set` "placeholder") carry a year only so the demo can show a
    past-paper label; they are not history and are never counted (D63).
    """
    year_filter: dict[str, Any] = {"$type": ["int", "long"]}
    bounds = {"$gte": from_year, "$lte": to_year}
    year_filter.update({op: value for op, value in bounds.items() if value is not None})
    query = {
        "status": "PUBLISHED",
        "subject_id": subject_id,
        "past_paper.year": year_filter,
        "seed_set": {"$ne": "placeholder"},
    }
    projection = {"question_id": 1, "version": 1, "topic_ids": 1, "past_paper": 1}
    return list(_questions().find(query, projection))


def find_practice_page(
    subject_id: ObjectId | None, skip: int, limit: int
) -> tuple[list[dict[str, Any]], int]:
    """D60: published unmarked writing-practice questions, by paper year then question number."""
    query: dict[str, Any] = {"status": "PUBLISHED", "practice_only": True}
    if subject_id is not None:
        query["subject_id"] = subject_id
    order = [("based_on.year", DESCENDING), ("based_on.question_no", ASCENDING), ("_id", ASCENDING)]
    rows = _questions().find(query).sort(order).skip(skip).limit(limit)
    return list(rows), _questions().count_documents(query)
