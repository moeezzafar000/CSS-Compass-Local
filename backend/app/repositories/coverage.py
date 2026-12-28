from typing import Any

from app.db import get_db


def published() -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Project only public metadata. Never include keys, reference answers or user data."""
    db = get_db()
    match = {"status": "PUBLISHED", "seed_set": {"$ne": "placeholder"}}
    resources = list(
        db.resources.find(match, {"subject_id": 1, "type": 1, "year": 1, "seed_set": 1})
    )
    fields = (
        "subject_id",
        "type",
        "question_id",
        "practice_only",
        "pilot_title",
        "seed_set",
        "rubric_version_id",
        "journal_version_id",
        "based_on",
    )
    questions = list(db.question_versions.find(match, {field: 1 for field in fields}))
    return resources, questions
