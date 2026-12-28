"""Synthetic question and rubric versions for the M03 attempt tests. All text is made up."""

from typing import Any

from bson import ObjectId

from tests.factories.learning import BASE_TIME, SUBJECT, T1, oid


def question_id(n: int) -> str:
    return oid("d", n)


def version_id(n: int) -> str:
    return oid("f", n)


def rubric_version_id(n: int) -> str:
    return oid("9", n)


def make_rubric(db, n: int = 1, question_type: str = "DESCRIPTIVE", status: str = "PUBLISHED"):
    document = {
        "_id": ObjectId(rubric_version_id(n)),
        "rubric_id": ObjectId(oid("8", n)),
        "version": 1,
        "question_type": question_type,
        "title": f"Rubric {n}",
        "subject_id": ObjectId(SUBJECT),
        "model_answer": "A synthetic model answer.",
        "concepts": [
            {
                "id": f"c{i}",
                "description": f"Point {i}",
                "aliases": [f"point {i}"],
                "weight": 1.0,
                "resource_ids": [],
                "caution_rules": [],
            }
            for i in range(1, 5)
        ],
        "human_criteria": [],
        "source_refs": [ObjectId(oid("e", 1))],
        "concepts_hash": "synthetic",
        "status": status,
        "revision": 1,
        "updated_at": BASE_TIME,
    }
    db.rubric_versions.insert_one(document)
    return document


def make_question(
    db,
    n: int,
    question_type: str = "MCQ",
    subject_id: str = SUBJECT,
    topic_ids: list[str] | None = None,
    status: str = "PUBLISHED",
    **fields: Any,
) -> str:
    """Insert one question version; returns the stable question id."""
    document: dict[str, Any] = {
        "_id": ObjectId(version_id(n)),
        "question_id": ObjectId(question_id(n)),
        "version": 1,
        "type": question_type,
        "prompt": f"Synthetic question {n}?",
        "subject_id": ObjectId(subject_id),
        "topic_ids": [ObjectId(t) for t in topic_ids or [T1]],
        "options": None,
        "key": {},
        "rubric_version_id": None,
        "max_mark": 1.0,
        "word_limit": None,
        "assessment_mode": "OBJECTIVE",
        "source_id": ObjectId(oid("e", 1)),
        "generated": False,
        "status": status,
        "revision": 1,
        "created_at": BASE_TIME,
        "updated_at": BASE_TIME,
    }
    if question_type == "MCQ":
        document["options"] = [{"id": "A", "text": "Yes"}, {"id": "B", "text": "No"}]
        document["key"] = {"option_id": "A"}
    elif question_type == "SHORT":
        document["key"] = {"accepted_answers": ["synthetic"]}
        document["max_mark"] = 5.0
    else:
        document.update(
            key={"model_answer": "A synthetic model answer."},
            max_mark=20.0,
            word_limit=400,
            assessment_mode="SEMANTIC",
        )
    document.update(fields)
    db.question_versions.insert_one(document)
    return question_id(n)
