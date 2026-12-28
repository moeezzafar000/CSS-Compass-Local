"""Fake attempts and evaluations so the M12 screens have something to show in development.

M03 and M09 do not write these yet. Everything is made up. Register a test account first
(its email must end in @example.test), then in backend/:

    uv run python -m scripts.seed_analytics student1@example.test

Safe to run again: it replaces only what it seeded before.
"""

import sys
from datetime import timedelta

from bson import ObjectId

from app.db import get_db
from app.repositories import analytics
from app.services.clock import utc_now

SEED = "seed-analytics"
SUBJECT = ObjectId("5eed00000000000000000001")
TOPICS = {
    ObjectId("5eed00000000000000000011"): "Constitutional development (sample)",
    ObjectId("5eed00000000000000000012"): "Foreign policy (sample)",
}
# (weeks ago, question number, type, topic index, method, mark, max mark, coverage)
ANSWERS = [
    (4, 1, "MCQ", 0, "KEY_MATCH", 0, 1, None),
    (4, 2, "MCQ", 0, "KEY_MATCH", 1, 1, None),
    (3, 3, "MCQ", 0, "KEY_MATCH", 1, 1, None),
    (3, 4, "ESSAY", 1, "HUMAN_REVIEW", 11, 20, None),
    (1, 1, "MCQ", 0, "KEY_MATCH", 1, 1, None),
    (1, 5, "ESSAY", 1, "SEMANTIC_FEEDBACK", None, 20, 0.55),
    (0, 6, "ESSAY", 1, "HUMAN_REVIEW", None, 20, None),
]


def seed(email: str) -> int:
    if not email.endswith("@example.test"):
        raise SystemExit("Refusing: only made-up accounts ending in @example.test are seeded.")
    db = get_db()
    user = db.users.find_one({"email_normalized": email.lower()})
    if user is None:
        raise SystemExit("No such account. Register it in the app first.")
    analytics.ensure_indexes()

    old = [d["_id"] for d in db.attempts.find({"user_id": user["_id"], "mode": SEED}, {"_id": 1})]
    db.evaluations.delete_many({"attempt_id": {"$in": old}})
    db.attempts.delete_many({"_id": {"$in": old}})
    for topic_id, name in TOPICS.items():
        db.topics.update_one(
            {"_id": topic_id},
            {"$set": {"name": name, "subject_id": SUBJECT, "code": f"SEED-{topic_id}"}},
            upsert=True,
        )

    now = utc_now()
    topic_ids = list(TOPICS)
    for weeks, number, kind, topic, method, mark, max_mark, coverage in ANSWERS:
        submitted_at = now - timedelta(weeks=weeks)
        question_id = ObjectId(f"5eed{number:020x}")
        status = "COMPLETED_PARTIAL" if mark is None else "COMPLETED"
        attempt_id = db.attempts.insert_one(
            {
                "user_id": user["_id"],
                "subject_id": SUBJECT,
                "mode": SEED,
                "status": status,
                "active": False,
                "started_at": submitted_at - timedelta(minutes=20),
                "submitted_at": submitted_at,
                "snapshots": [
                    {
                        "question_id": question_id,
                        "version": 1,
                        "type": kind,
                        "topic_ids": [topic_ids[topic]],
                        "max_mark": max_mark,
                    }
                ],
            }
        ).inserted_id
        db.evaluations.insert_one(
            {
                "attempt_id": attempt_id,
                "user_id": user["_id"],
                "revision": 1,
                "config_hash": SEED,
                "created_at": submitted_at,
                "result_items": [
                    {
                        "question_id": question_id,
                        "type": kind,
                        "method": method,
                        "mark": mark,
                        "max_mark": max_mark,
                        "coverage_index": coverage,
                        "rubric_version": None,
                    }
                ],
            }
        )
    return len(ANSWERS)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(f"Seeded {seed(sys.argv[1])} sample answers.")
