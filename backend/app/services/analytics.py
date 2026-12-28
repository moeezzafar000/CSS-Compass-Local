"""API-21: a student's own progress (docs/modules/M12.md sections 4 and 5).

M12 only reads stored marks. The per-topic rule is the shared one in `evidence.py`, so the
dashboard and the M04 recommendations can never disagree about a topic.
"""

from collections import defaultdict
from datetime import datetime

from bson import ObjectId

from app.repositories import analytics
from app.schemas.analytics import MyAnalyticsOut, MyAnalyticsQuery, TopicRow
from app.services import evidence
from app.services.analytics_metrics import (
    ResultRow,
    day_bounds,
    method_totals,
    safe_pct,
    type_breakdown,
    weekly_trend,
)
from app.services.clock import utc_now

UNKNOWN_TOPIC = "Unknown topic"


def _topic_rows(items: list[evidence.ScoredItem]) -> list[TopicRow]:
    """One row per (topic, method). A topic with both methods gets two rows (decision D5)."""
    indicators = evidence.topic_indicators(items)
    names = analytics.topic_names(ObjectId(t) for t in indicators if ObjectId.is_valid(t))
    rows = [
        TopicRow(
            topic_id=topic_id,
            name=names.get(ObjectId(topic_id), UNKNOWN_TOPIC)
            if ObjectId.is_valid(topic_id)
            else UNKNOWN_TOPIC,
            attempts=sum(1 for i in items if i.method == found.method and topic_id in i.topic_ids),
            distinct_questions=found.n,
            pct=safe_pct(sum(i.x for i in found.kept), found.n),
            label=found.label,
            method=found.method,
        )
        for topic_id, group in indicators.items()
        for found in group
    ]
    return sorted(rows, key=lambda row: (row.name, row.topic_id, row.method))


def build_for_user(user_id: ObjectId, query: MyAnalyticsQuery) -> MyAnalyticsOut:
    subject_id = None if query.subject_id is None else ObjectId(query.subject_id)
    question_type = None if query.question_type is None else query.question_type.value
    start, end = day_bounds(query.from_, query.to)
    documents = analytics.find_result_rows(user_id, subject_id, question_type, start, end)
    rows = [_row(d) for d in documents]
    filtered = any(v is not None for v in (subject_id, question_type, start, end))
    items = evidence.load_scored_items(user_id, subject_id, question_type, start, end)
    subjects = defaultdict(list)
    for doc, row in zip(documents, rows, strict=True):
        if doc.get("subject_id"):
            subjects[str(doc["subject_id"])].append(row)
    return MyAnalyticsOut(
        answers=len(rows),
        attempts=len({doc["attempt_id"] for doc in documents}),
        by_subject=[{"subject_id": key, "by_method": method_totals(group)}
                    for key, group in sorted(subjects.items())],
        by_method=method_totals(rows),
        by_topic=_topic_rows(items),
        by_type=type_breakdown(rows),
        over_time=weekly_trend(rows),
        empty=not rows and not (filtered and analytics.has_results(user_id)),
        generated_at=utc_now(),
    )


def _row(document: dict) -> ResultRow:
    submitted_at: datetime = document["submitted_at"]
    return ResultRow(
        question_type=document["question_type"],
        method=document.get("method", ""),
        mark=document.get("mark"),
        max_mark=document.get("max_mark"),
        coverage_index=document.get("coverage_index"),
        rubric_version=document.get("rubric_version"),
        submitted_at=submitted_at,
    )
