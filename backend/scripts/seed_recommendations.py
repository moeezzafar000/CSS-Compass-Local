"""Made-up study data so student1 gets the M04 worked example (docs/modules/M04.md section 5).

One subject with topics T1 to T4, resources a1 to a7, and the 11 marked answers of the example,
one attempt each, oldest first. Resources a3 and a5 are opened. Everything is synthetic.
Register the account first (its email must end in @example.test), then in backend/:

    uv run python -m scripts.seed_recommendations student1@example.test

Safe to run again: it replaces only what it seeded before. Use an account with no other
practice: the M12 seed (seed_analytics) adds evidence that changes this result.
"""

import sys
from datetime import UTC, datetime, timedelta

from bson import ObjectId
from pymongo.database import Database

from app.db import get_db

SEED = "SEED-M04"
VERSION = "2026"
BASE_TIME = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)
TOPIC_NAMES = ("Constitutional development", "Foreign policy", "Economy", "Geography")
# (question number, type, topic number T1..T4, max mark, marks oldest first)
WORKED_EVIDENCE = [
    (1, "SHORT", 1, 5, [1, 2]),
    (2, "SHORT", 1, 5, [2.5]),
    (3, "SHORT", 1, 5, [3]),
    (4, "MCQ", 2, 1, [0]),
    (5, "MCQ", 2, 1, [0]),
    (6, "MCQ", 2, 1, [1]),
    (7, "MCQ", 2, 1, [0]),
    (8, "MCQ", 3, 1, [1]),
    (9, "MCQ", 4, 1, [1]),
    (10, "MCQ", 4, 1, [1]),
    (11, "MCQ", 4, 1, [1]),
]
# (resource number a1..a7, type, topic number, opened)
WORKED_RESOURCES = [
    (1, "NOTE", 2, False),
    (2, "PAPER", 2, False),
    (3, "NOTE", 2, True),
    (4, "NOTE", 1, False),
    (5, "MODEL_ANSWER", 1, True),
    (6, "VIDEO", 3, False),
    (7, "NOTE", 4, False),
]


def _id(kind: int, n: int) -> ObjectId:
    """Fixed readable ids: kind 1 subject, 2 topic, 3 resource, 4 question."""
    return ObjectId(f"5eed{kind:02x}{n:018x}")


SUBJECT = _id(1, 1)


def seed(email: str) -> int:
    if not email.endswith("@example.test"):
        raise SystemExit("Refusing: only made-up accounts ending in @example.test are seeded.")
    db = get_db()
    user = db.users.find_one({"email_normalized": email.lower()})
    if user is None:
        raise SystemExit("No such account. Register it in the app first.")
    user_id = user["_id"]

    old = [d["_id"] for d in db.attempts.find({"user_id": user_id, "mode": SEED}, {"_id": 1})]
    db.evaluations.delete_many({"attempt_id": {"$in": old}})
    db.attempts.delete_many({"_id": {"$in": old}})

    db.subjects.update_one(
        {"_id": SUBJECT},
        {
            "$set": {
                "code": SEED,
                "name": "Pakistan Affairs (sample)",
                "group": "COMPULSORY",
                "syllabus_version": VERSION,
                "display_order": 1,
                "available_content_count": 0,
            }
        },
        upsert=True,
    )
    for number, name in enumerate(TOPIC_NAMES, start=1):
        db.topics.update_one(
            {"_id": _id(2, number)},
            {
                "$set": {
                    "subject_id": SUBJECT,
                    "parent_id": None,
                    "code": f"T{number}",
                    "name": f"{name} (sample)",
                    "syllabus_version": VERSION,
                    "display_order": number,
                    "available_content_count": 0,
                }
            },
            upsert=True,
        )
    for number, kind, topic, _ in WORKED_RESOURCES:
        db.resources.update_one(
            {"_id": _id(3, number)},
            {
                "$set": {
                    "type": kind,
                    "title": f"Sample resource a{number}",
                    "subject_id": SUBJECT,
                    "topic_ids": [_id(2, topic)],
                    "source_id": None,
                    "file_key": None,
                    "body_markdown": "Made-up text for development.",
                    "year": None,
                    "status": "PUBLISHED",
                    "revision": 1,
                    "updated_at": BASE_TIME,
                }
            },
            upsert=True,
        )
    resource_ids = [_id(3, number) for number, *_ in WORKED_RESOURCES]
    db.activity_events.delete_many({"user_id": user_id, "resource_id": {"$in": resource_ids}})
    db.activity_events.insert_many(
        [
            {"user_id": user_id, "resource_id": _id(3, n), "event": "OPENED", "at": BASE_TIME}
            for n, _, _, opened in WORKED_RESOURCES
            if opened
        ]
    )

    step = 0
    for number, kind, topic, max_mark, marks in WORKED_EVIDENCE:
        for mark in marks:
            _insert_attempt(db, user_id, number, kind, topic, max_mark, mark, step)
            step += 1
    return step


def _insert_attempt(
    db: Database,
    user_id: ObjectId,
    number: int,
    kind: str,
    topic: int,
    max_mark: int,
    mark: float,
    step: int,
) -> None:
    question_id = _id(4, number)
    submitted_at = BASE_TIME + timedelta(hours=step)
    attempt_id = db.attempts.insert_one(
        {
            "user_id": user_id,
            "subject_id": SUBJECT,
            "mode": SEED,
            "status": "COMPLETED",
            "active": False,
            "snapshots": [
                {
                    "question_id": question_id,
                    "version": 1,
                    "type": kind,
                    "prompt": f"Sample question {number} (made up)",
                    "topic_ids": [_id(2, topic)],
                    "max_mark": max_mark,
                }
            ],
            "responses": [],
            "started_at": submitted_at - timedelta(minutes=30),
            "submitted_at": submitted_at,
            "evaluation_revision": 1,
            "revision": 1,
        }
    ).inserted_id
    db.evaluations.insert_one(
        {
            "attempt_id": attempt_id,
            "user_id": user_id,
            "revision": 1,
            "config_hash": SEED,
            "result_items": [
                {
                    "question_id": question_id,
                    "type": kind,
                    "method": "KEY_MATCH",
                    "mark": mark,
                    "max_mark": max_mark,
                    "coverage_index": None,
                    "rubric_version": None,
                }
            ],
            "overall_mark": None,
            "created_at": submitted_at + timedelta(minutes=1),
        }
    )


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit(__doc__)
    print(f"Seeded {seed(sys.argv[1])} sample answers.")
