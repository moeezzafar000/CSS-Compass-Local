"""The stored `available_content_count` of subjects and topics (API-07, API-08).

It is published resources plus published questions, the same total that `scripts.seed` writes at
a load. The review service calls `refresh` after an item is published or withdrawn, so the count
on a subject or topic page never lags behind what students can open (D62).
"""

from collections.abc import Iterable

from bson import ObjectId

from app.db import get_db

_CONTENT = ("resources", "question_versions")


def _published(field: str, value: ObjectId) -> int:
    db = get_db()
    return sum(db[name].count_documents({"status": "PUBLISHED", field: value}) for name in _CONTENT)


def refresh(subject_id: ObjectId, topic_ids: Iterable[ObjectId]) -> None:
    """Recount one subject and some topics. Uses the {status, subject_id} and topic indexes of
    each content collection, and runs once per publish or withdraw."""
    db = get_db()
    db["subjects"].update_one(
        {"_id": subject_id},
        {"$set": {"available_content_count": _published("subject_id", subject_id)}},
    )
    for topic_id in set(topic_ids):
        db["topics"].update_one(
            {"_id": topic_id},
            {"$set": {"available_content_count": _published("topic_ids", topic_id)}},
        )
