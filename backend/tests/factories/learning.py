"""Synthetic learning data in the contract shape (attempts, evaluations, catalogue).

Tests insert straight into the `_test` database: M03 and M09 writers do not exist yet, and
app code has no fake marks. Field names follow the API Contracts doc and M04 decision D10.
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from bson import ObjectId

BASE_TIME = datetime(2026, 11, 2, 9, 0, tzinfo=UTC)


def oid(kind: str, n: int) -> str:
    """A readable fixed 24-hex id: the kind letter, then n in hex, zero-padded."""
    return f"{kind}{n:0{24 - len(kind)}x}"


SUBJECT = oid("c", 1)
OTHER_SUBJECT = oid("c", 2)
T1, T2, T3, T4 = (oid("b", n) for n in (1, 2, 3, 4))
A = {n: oid("a", n) for n in range(1, 8)}  # resources a1..a7


def question(n: int) -> str:
    return oid("d", n)


# Section 5 worked example: (topic, question n, type, max_mark, marks oldest first).
WORKED_EVIDENCE = [
    (T1, 1, "SHORT", 5, [1, 2]),
    (T1, 2, "SHORT", 5, [2.5]),
    (T1, 3, "SHORT", 5, [3]),
    (T2, 4, "MCQ", 1, [0]),
    (T2, 5, "MCQ", 1, [0]),
    (T2, 6, "MCQ", 1, [1]),
    (T2, 7, "MCQ", 1, [0]),
    (T3, 8, "MCQ", 1, [1]),
    (T4, 9, "MCQ", 1, [1]),
    (T4, 10, "MCQ", 1, [1]),
    (T4, 11, "MCQ", 1, [1]),
]
# (resource, type, topic, opened)
WORKED_RESOURCES = [
    (A[1], "NOTE", T2, False),
    (A[2], "PAPER", T2, False),
    (A[3], "NOTE", T2, True),
    (A[4], "NOTE", T1, False),
    (A[5], "MODEL_ANSWER", T1, True),
    (A[6], "VIDEO", T3, False),
    (A[7], "NOTE", T4, False),
]


def make_subject(
    db, subject_id: str = SUBJECT, group: str = "COMPULSORY", order: int = 1, version: str = "2026"
) -> str:
    db.subjects.insert_one(
        {
            "_id": ObjectId(subject_id),
            "code": f"S{order}",
            "name": f"Subject {order}",
            "group": group,
            "syllabus_version": version,
            "display_order": order,
            "available_content_count": 0,
        }
    )
    return subject_id


def make_topic(
    db, topic_id: str, subject_id: str = SUBJECT, order: int = 1, version: str = "2026"
) -> str:
    db.topics.insert_one(
        {
            "_id": ObjectId(topic_id),
            "subject_id": ObjectId(subject_id),
            "parent_id": None,
            "code": f"T{order}",
            "name": f"Topic {order}",
            "syllabus_version": version,
            "display_order": order,
            "available_content_count": 0,
        }
    )
    return topic_id


def make_resource(
    db,
    resource_id: str,
    resource_type: str,
    topic_ids: list[str],
    subject_id: str = SUBJECT,
    status: str = "PUBLISHED",
) -> str:
    db.resources.insert_one(
        {
            "_id": ObjectId(resource_id),
            "type": resource_type,
            "title": f"Resource {resource_id[-2:]}",
            "subject_id": ObjectId(subject_id),
            "topic_ids": [ObjectId(t) for t in topic_ids],
            "source_id": ObjectId(oid("e", 1)),
            "file_key": None,
            "body_markdown": "Team-written synthetic text.",
            "year": None,
            "status": status,
            "revision": 1,
            "updated_at": BASE_TIME,
        }
    )
    return resource_id


def open_resource(db, user_id: ObjectId, resource_id: str, event: str = "OPENED") -> None:
    db.activity_events.insert_one(
        {"user_id": user_id, "resource_id": ObjectId(resource_id), "event": event, "at": BASE_TIME}
    )


def make_marked_attempt(
    db,
    user_id: ObjectId,
    items: list[dict[str, Any]],
    *,
    subject_id: str = SUBJECT,
    status: str = "COMPLETED",
    submitted_at: datetime = BASE_TIME,
    revisions: int = 1,
) -> ObjectId:
    """One attempt with frozen snapshots and its evaluation(s).

    Each item: question_id, type, topic_ids, max_mark, mark (None = pending), and optional
    method (default KEY_MATCH). With `revisions` > 1, older revisions get mark 0 so a test
    fails loudly if they are ever read; the highest revision carries the given marks.
    """
    attempt_id = ObjectId()
    snapshots = [
        {
            "question_id": ObjectId(item["question_id"]),
            "version": 1,
            "type": item["type"],
            "prompt": "Synthetic prompt",
            "topic_ids": [ObjectId(t) for t in item["topic_ids"]],
            "max_mark": item["max_mark"],
            "key": {"answer": "SECRET-KEY-DO-NOT-LEAK"},
        }
        for item in items
    ]
    db.attempts.insert_one(
        {
            "_id": attempt_id,
            "user_id": user_id,
            "subject_id": ObjectId(subject_id),
            "mode": "TOPIC",
            "status": status,
            "active": False,
            "snapshots": snapshots,
            "responses": [],
            "started_at": submitted_at - timedelta(minutes=30),
            "submitted_at": submitted_at,
            "evaluation_revision": revisions,
            "revision": 1,
        }
    )
    for revision in range(1, revisions + 1):
        final = revision == revisions
        result_items = [
            {
                "question_id": ObjectId(item["question_id"]),
                "type": item["type"],
                "method": item.get("method", "KEY_MATCH"),
                "mark": item["mark"] if final else 0,
                "max_mark": item["max_mark"],
                "coverage_index": item.get("coverage_index"),
                "rubric_version": None,
                "index_status": "NOT_APPLICABLE",
                "concepts": [],
                "feedback": [],
                "resource_links": [],
            }
            for item in items
        ]
        db.evaluations.insert_one(
            {
                "attempt_id": attempt_id,
                "user_id": user_id,
                "revision": revision,
                "config_hash": "synthetic",
                "result_items": result_items,
                "overall_mark": None,
                "created_at": submitted_at + timedelta(minutes=revision),
            }
        )
    return attempt_id


def seed_catalogue(db) -> None:
    """Subject, topics T1..T4 in syllabus order, and resources a1..a7 of the worked example."""
    make_subject(db)
    for order, topic_id in enumerate((T1, T2, T3, T4), start=1):
        make_topic(db, topic_id, order=order)
    for resource_id, resource_type, topic_id, _ in WORKED_RESOURCES:
        make_resource(db, resource_id, resource_type, [topic_id])


def seed_worked_example(db, user_id: ObjectId, *, open_events: bool = True) -> None:
    """The M04 section 5 evidence: one attempt per mark, oldest first, an hour apart."""
    step = 0
    for topic_id, n, kind, max_mark, marks in WORKED_EVIDENCE:
        for mark in marks:
            item = {
                "question_id": question(n),
                "type": kind,
                "topic_ids": [topic_id],
                "max_mark": max_mark,
                "mark": mark,
            }
            make_marked_attempt(db, user_id, [item], submitted_at=BASE_TIME + timedelta(hours=step))
            step += 1
    if open_events:
        for resource_id, _, _, opened in WORKED_RESOURCES:
            if opened:
                open_resource(db, user_id, resource_id)
