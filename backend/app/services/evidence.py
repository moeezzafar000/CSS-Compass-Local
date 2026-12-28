"""Learning evidence: which marks count, and the per-topic rule (SRS Algorithm 5.4).

Shared by M04 recommendations and M12 analytics, so both read marks the same way.
See docs/modules/M04.md sections 4.1 to 4.2 (steps 1 to 5).

- `load_scored_items` is the only part that reads the database (through repositories).
- Everything else is a pure function over `ScoredItem`s, unit-tested without MongoDB.

Only real marks count: KEY_MATCH and RULE_CHECK (OBJECTIVE) and HUMAN_REVIEW (REVIEWER).
SEMANTIC_FEEDBACK items and coverage indices are advisory and never enter a score.
A missing mark is skipped, never treated as 0.
"""

import logging
from collections import defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from bson import ObjectId

from app.repositories import attempts, evaluations
from app.schemas.recommendations import Label, MethodGroup

logger = logging.getLogger(__name__)

WINDOW = 5  # most recent distinct questions kept per (topic, method group)
MIN_EVIDENCE = 3  # n needed for a label
NEUTRAL = 0.5
NEEDS_PRACTICE_BELOW = 0.50
STRONG_FROM = 0.75
DECIMALS = 4

METHOD_GROUPS = {
    "KEY_MATCH": MethodGroup.OBJECTIVE,
    "RULE_CHECK": MethodGroup.OBJECTIVE,
    "HUMAN_REVIEW": MethodGroup.REVIEWER,
}


@dataclass(frozen=True)
class ScoredItem:
    """One marked answer that counts as evidence. `x` is mark / max_mark in [0, 1]."""

    question_id: str
    question_type: str
    topic_ids: tuple[str, ...]
    subject_id: str
    method: MethodGroup
    mark: float
    max_mark: float
    x: float
    submitted_at: datetime
    evaluation_revision: int
    # Which attempt the mark came from, so a stored recommendation can point back at the
    # evidence it used (A1.19). Empty only for items built by hand in tests.
    attempt_id: str = ""


@dataclass(frozen=True)
class TopicIndicator:
    """The rule's result for one (topic, method group). `s` is None when n is 0."""

    topic_id: str
    method: MethodGroup | None
    n: int
    s: float | None
    label: Label | None
    s_rank: float
    kept: tuple[ScoredItem, ...]


# ---- pure rule ---------------------------------------------------------------


def normalize(mark: float, max_mark: float | None) -> float | None:
    """x = mark / max_mark clamped to [0, 1]. None (item dropped) if max_mark is missing or 0."""
    if max_mark is None or max_mark <= 0:
        logger.warning("Evidence item dropped: max_mark is %r", max_mark)
        return None
    x = mark / max_mark
    if x > 1 or x < 0:
        logger.warning("Evidence mark %r outside 0..%r; clamped", mark, max_mark)
    return min(max(x, 0.0), 1.0)


def latest_evaluations(documents: Iterable[dict[str, Any]]) -> dict[Any, dict[str, Any]]:
    """Keep only the highest revision per attempt: a re-evaluation replaces the older one."""
    latest: dict[Any, dict[str, Any]] = {}
    for document in documents:
        current = latest.get(document["attempt_id"])
        if current is None or document["revision"] > current["revision"]:
            latest[document["attempt_id"]] = document
    return latest


def _recency(item: ScoredItem) -> tuple[datetime, int, str]:
    return (item.submitted_at, item.evaluation_revision, item.question_id)


def retain_latest(items: Iterable[ScoredItem], window: int = WINDOW) -> list[ScoredItem]:
    """One item per question (the latest), then the `window` most recent questions, newest first.

    A retry on the same question replaces the earlier mark instead of adding evidence (BR-09).
    """
    by_question: dict[str, ScoredItem] = {}
    for item in items:
        current = by_question.get(item.question_id)
        if current is None or _recency(item) > _recency(current):
            by_question[item.question_id] = item
    return sorted(by_question.values(), key=_recency, reverse=True)[:window]


def smoothed_score(xs: Sequence[float]) -> float | None:
    """s = (1 + sum x) / (2 + n): add-one smoothing. None when there is no evidence."""
    if not xs:
        return None
    return (1 + sum(xs)) / (2 + len(xs))


def classify(s: float | None, n: int) -> Label | None:
    """Label from s and n. None when n is 0. Compares s rounded to 4 decimals."""
    if n == 0 or s is None:
        return None
    if n < MIN_EVIDENCE:
        return Label.INSUFFICIENT_EVIDENCE
    rounded = round(s, DECIMALS)
    if rounded < NEEDS_PRACTICE_BELOW:
        return Label.NEEDS_PRACTICE
    if rounded < STRONG_FROM:
        return Label.DEVELOPING
    return Label.STRONG


def s_rank(s: float | None, n: int) -> float:
    """The ranking score: s once there are MIN_EVIDENCE questions, else neutral 0.5."""
    return s if s is not None and n >= MIN_EVIDENCE else NEUTRAL


def untried(topic_id: str) -> TopicIndicator:
    return TopicIndicator(topic_id, None, 0, None, None, NEUTRAL, ())


def indicator(topic_id: str, method: MethodGroup, items: Iterable[ScoredItem]) -> TopicIndicator:
    kept = tuple(retain_latest(items))
    s = smoothed_score([item.x for item in kept])
    n = len(kept)
    return TopicIndicator(topic_id, method, n, s, classify(s, n), s_rank(s, n), kept)


def topic_indicators(items: Iterable[ScoredItem]) -> dict[str, list[TopicIndicator]]:
    """One indicator per (topic, method group). A multi-topic question counts in each topic.

    OBJECTIVE and REVIEWER marks are separate groups and are never averaged together.
    """
    groups: dict[tuple[str, MethodGroup], list[ScoredItem]] = defaultdict(list)
    for item in items:
        for topic_id in set(item.topic_ids):
            groups[(topic_id, item.method)].append(item)
    result: dict[str, list[TopicIndicator]] = defaultdict(list)
    for (topic_id, method), grouped in sorted(groups.items()):
        result[topic_id].append(indicator(topic_id, method, grouped))
    return dict(result)


_METHOD_ORDER = {MethodGroup.OBJECTIVE: 0, MethodGroup.REVIEWER: 1}


def choose_indicator(indicators: Sequence[TopicIndicator]) -> TopicIndicator:
    """The group that speaks for a topic (M04 step 5).

    A group with n >= 3 and the lowest s wins. If none has n >= 3, the group with the largest n
    (ties: OBJECTIVE) speaks, and its s_rank is neutral.
    """
    labelled = [i for i in indicators if i.n >= MIN_EVIDENCE]
    if labelled:
        return min(labelled, key=lambda i: (round(i.s, DECIMALS), _METHOD_ORDER[i.method]))
    return min(indicators, key=lambda i: (-i.n, _METHOD_ORDER[i.method]))


# ---- loader --------------------------------------------------------------------


def _scored_item(
    result: dict[str, Any], snapshot: dict[str, Any], attempt: dict[str, Any], revision: int
) -> ScoredItem | None:
    method = METHOD_GROUPS.get(result.get("method"))
    if method is None or result.get("mark") is None:
        return None
    max_mark = result.get("max_mark", snapshot.get("max_mark"))
    x = normalize(result["mark"], max_mark)
    if x is None:
        return None
    return ScoredItem(
        question_id=str(snapshot["question_id"]),
        question_type=snapshot["type"],
        topic_ids=tuple(str(t) for t in snapshot.get("topic_ids", [])),
        subject_id=str(attempt["subject_id"]),
        method=method,
        mark=result["mark"],
        max_mark=max_mark,
        x=x,
        submitted_at=attempt["submitted_at"],
        evaluation_revision=revision,
        attempt_id=str(attempt.get("_id", "")),
    )


def load_scored_items(
    user_id: ObjectId,
    subject_id: ObjectId | None = None,
    question_type: str | None = None,
    from_: datetime | None = None,
    to: datetime | None = None,
) -> list[ScoredItem]:
    """The user's eligible marks (M04 section 4.1), after the filters.

    Topics and question type come from the attempt's frozen snapshot, so a later edit to a
    question never changes old evidence.
    """
    latest = latest_evaluations(evaluations.find_for_user(user_id))
    if not latest:
        return []
    marked = attempts.find_marked_for_user(user_id, latest.keys(), subject_id, from_, to)
    items: list[ScoredItem] = []
    for attempt in marked:
        evaluation = latest[attempt["_id"]]
        snapshots = {str(s["question_id"]): s for s in attempt.get("snapshots", [])}
        for result in evaluation.get("result_items", []):
            snapshot = snapshots.get(str(result.get("question_id")))
            if snapshot is None:
                continue
            if question_type is not None and snapshot.get("type") != question_type:
                continue
            item = _scored_item(result, snapshot, attempt, evaluation["revision"])
            if item is not None:
                items.append(item)
    return items
