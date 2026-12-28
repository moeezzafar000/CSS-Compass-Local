"""U1-U14: the M04 rule as pure functions (docs/modules/M04.md section 9). No database."""

import random
from datetime import timedelta

import pytest
from bson import ObjectId

from app.schemas.recommendations import Label, MethodGroup, Reason
from app.services import evidence
from app.services import recommendations as rec
from app.services.evidence import ScoredItem
from tests.factories.learning import (
    BASE_TIME,
    SUBJECT,
    T1,
    T2,
    T3,
    T4,
    WORKED_EVIDENCE,
    WORKED_RESOURCES,
    question,
)

TOPICS = {T1: SUBJECT, T2: SUBJECT, T3: SUBJECT, T4: SUBJECT}


def scored(
    q: int,
    x: float,
    *,
    topics: tuple[str, ...] = (T1,),
    kind: str = "MCQ",
    method: MethodGroup = MethodGroup.OBJECTIVE,
    hour: int = 0,
    revision: int = 1,
) -> ScoredItem:
    return ScoredItem(
        question_id=question(q),
        question_type=kind,
        topic_ids=topics,
        subject_id=SUBJECT,
        method=method,
        mark=x,
        max_mark=1,
        x=x,
        submitted_at=BASE_TIME + timedelta(hours=hour),
        evaluation_revision=revision,
    )


def worked_items() -> list[ScoredItem]:
    items, hour = [], 0
    for topic_id, n, kind, max_mark, marks in WORKED_EVIDENCE:
        for mark in marks:
            items.append(
                ScoredItem(
                    question(n), kind, (topic_id,), SUBJECT, MethodGroup.OBJECTIVE,
                    mark, max_mark, mark / max_mark, BASE_TIME + timedelta(hours=hour), 1,
                )
            )  # fmt: skip
            hour += 1
    return items


def worked_documents() -> list[dict]:
    return [
        {"_id": ObjectId(rid), "type": kind, "topic_ids": [ObjectId(topic_id)]}
        for rid, kind, topic_id, _ in WORKED_RESOURCES
    ]


WORKED_OPENED = {rid for rid, _, _, opened in WORKED_RESOURCES if opened}


def run(items, documents, opened=WORKED_OPENED, question_type=None):
    candidates = rec.candidates(TOPICS, evidence.topic_indicators(items), question_type)
    return candidates, rec.select(rec.rank_resources(documents, candidates, opened))


def test_u1_worked_mean_is_developing() -> None:
    assert rec.smoothed_score([0.4, 0.5, 0.6]) == pytest.approx(0.5)
    assert rec.classify(0.5, 3) == Label.DEVELOPING


@pytest.mark.parametrize(
    ("s", "label"),
    [
        (0.4999, Label.NEEDS_PRACTICE),
        (0.50, Label.DEVELOPING),
        (0.7499, Label.DEVELOPING),
        (0.75, Label.STRONG),
        (0.49999999999, Label.DEVELOPING),  # rounds to 0.5000 before comparing
    ],
)
def test_u2_label_boundaries(s: float, label: Label) -> None:
    assert rec.classify(s, 3) == label


def test_u3_two_questions_are_insufficient_and_neutral() -> None:
    chosen = evidence.indicator(T1, MethodGroup.OBJECTIVE, [scored(1, 0), scored(2, 0, hour=1)])
    assert chosen.label == Label.INSUFFICIENT_EVIDENCE
    assert chosen.s_rank == 0.5


def test_u4_one_wrong_mcq_is_a_third_never_zero() -> None:
    assert round(rec.smoothed_score([0.0]), 4) == 0.3333


def test_u5_no_evidence_is_none_not_zero() -> None:
    assert rec.smoothed_score([]) is None
    assert rec.classify(None, 0) is None
    untried = evidence.untried(T1)
    assert (untried.s, untried.s_rank, untried.label, untried.method) == (None, 0.5, None, None)


def test_u6_normalize() -> None:
    assert rec.normalize(2.5, 5) == 0.5
    assert rec.normalize(7, 5) == 1.0
    assert rec.normalize(1, 0) is None
    assert rec.normalize(1, None) is None


def test_u7_repeated_question_keeps_only_the_latest() -> None:
    items = [scored(1, 0.2, hour=0), scored(1, 0.4, hour=5), scored(2, 0.5), scored(3, 0.6)]
    kept = rec.retain_latest(items)
    assert len(kept) == 3
    assert {i.question_id: i.x for i in kept}[question(1)] == 0.4


def test_u8_re_evaluation_replaces_the_older_revision() -> None:
    documents = [
        {"attempt_id": "x", "revision": 1, "result_items": ["old"]},
        {"attempt_id": "x", "revision": 2, "result_items": ["new"]},
        {"attempt_id": "y", "revision": 1, "result_items": ["only"]},
    ]
    latest = evidence.latest_evaluations(reversed(documents))
    assert latest["x"]["result_items"] == ["new"]
    assert latest["y"]["revision"] == 1
    # Same question, same time: the higher evaluation revision is the latest.
    kept = rec.retain_latest([scored(1, 0.1, revision=1), scored(1, 0.9, revision=2)])
    assert [i.x for i in kept] == [0.9]


def test_u9_window_keeps_the_five_most_recent_questions() -> None:
    items = [scored(q, 1.0 if q < 3 else 0.0, hour=q) for q in range(1, 8)]
    kept = rec.retain_latest(items)
    assert [i.question_id for i in kept] == [question(q) for q in (7, 6, 5, 4, 3)]
    assert rec.WINDOW == 5


def test_u10_objective_and_reviewer_are_never_averaged() -> None:
    items = [scored(q, 1.0, hour=q) for q in (1, 2, 3)] + [
        scored(q, 0.0, method=MethodGroup.REVIEWER, hour=q) for q in (4, 5, 6)
    ]
    groups = evidence.topic_indicators(items)[T1]
    assert {(g.method, g.n, round(g.s, 4)) for g in groups} == {
        (MethodGroup.OBJECTIVE, 3, 0.8),
        (MethodGroup.REVIEWER, 3, 0.2),
    }
    # The topic speaks through the weaker labelled group, not a blend (0.5).
    assert evidence.choose_indicator(groups).method == MethodGroup.REVIEWER


def test_u11_semantic_and_null_marks_are_ignored() -> None:
    snapshot = {"question_id": question(1), "type": "ESSAY", "topic_ids": [T1], "max_mark": 10}
    attempt = {"subject_id": SUBJECT, "submitted_at": BASE_TIME}
    semantic = {"method": "SEMANTIC_FEEDBACK", "mark": 7, "coverage_index": 0.9}
    pending = {"method": "HUMAN_REVIEW", "mark": None, "max_mark": 10}
    reviewed = {"method": "HUMAN_REVIEW", "mark": 4, "max_mark": 10}
    assert evidence._scored_item(semantic, snapshot, attempt, 1) is None
    assert evidence._scored_item(pending, snapshot, attempt, 1) is None
    item = evidence._scored_item(reviewed, snapshot, attempt, 1)
    assert (item.method, item.x) == (MethodGroup.REVIEWER, 0.4)


def test_u12_rank_and_float_noise() -> None:
    assert rec.rank(need=0.6667, type_match=1, not_opened=1) == 0.8
    assert 0.1 + 0.2 != 0.3
    noisy = rec.Ranked("b" * 24, T1, rec.rank(0.5, 0, 0) + (0.1 + 0.2 - 0.3), 0.5, 0, 0)
    assert rec.rank(0.5, 0, 0) == 0.3
    assert round(noisy.rank, 4) == 0.3
    clean = rec.Ranked("a" * 24, T2, 0.3, 0.5, 0, 0)
    rounded = rec.Ranked(noisy.resource_id, T1, round(noisy.rank, 4), 0.5, 0, 0)
    assert [r.resource_id for r in rec.select([rounded, clean])] == ["a" * 24, "b" * 24]


def test_u13_worked_example_selection() -> None:
    candidates, chosen = run(worked_items(), worked_documents())
    assert T4 not in candidates  # STRONG, D1
    assert [(r.resource_id[-1], r.rank) for r in chosen] == [
        ("1", 0.8),
        ("3", 0.7),
        ("4", 0.7),
        ("6", 0.7),
        ("5", 0.3),
    ]
    t1, t2, t3 = candidates[T1], candidates[T2], candidates[T3]
    assert (t1.indicator.label, t1.reason, t1.focus_question_type) == (
        Label.DEVELOPING,
        Reason.WEAK_TOPIC,
        "SHORT",
    )
    assert (t2.indicator.label, t2.indicator.n, round(t2.indicator.s, 4)) == (
        Label.NEEDS_PRACTICE,
        4,
        0.3333,
    )
    assert (t3.indicator.label, t3.reason, t3.indicator.s_rank) == (
        Label.INSUFFICIENT_EVIDENCE,
        Reason.NOT_PRACTISED,
        0.5,
    )


def test_u14_shuffled_input_gives_identical_output() -> None:
    expected = run(worked_items(), worked_documents())
    rng = random.Random(4)
    for _ in range(20):
        items, documents = worked_items(), worked_documents()
        rng.shuffle(items)
        rng.shuffle(documents)
        assert run(items, documents) == expected


def test_multi_topic_question_counts_in_each_topic() -> None:
    groups = evidence.topic_indicators([scored(1, 0.0, topics=(T1, T2))])
    assert set(groups) == {T1, T2}
    assert groups[T1][0].n == groups[T2][0].n == 1


def test_resource_on_two_topics_is_kept_once_under_the_better_topic() -> None:
    candidates, _ = run(worked_items(), [])
    shared = {"_id": ObjectId("a" * 24), "type": "NOTE", "topic_ids": [ObjectId(T1), ObjectId(T2)]}
    [ranked] = rec.rank_resources([shared], candidates, set())
    assert (ranked.topic_id, ranked.rank) == (T2, 0.8)


def test_type_filter_gives_type_weakness() -> None:
    mcq_only = [i for i in worked_items() if i.question_type == "MCQ"]
    candidates, _ = run(mcq_only, worked_documents(), question_type="MCQ")
    assert candidates[T2].reason == Reason.TYPE_WEAKNESS
    assert candidates[T1].reason == Reason.NOT_PRACTISED  # untried under the filter
    assert candidates[T1].focus_question_type == "MCQ"


def test_cold_start_order_and_caps() -> None:
    docs = [
        {"_id": ObjectId(f"{n:024x}"), "type": kind, "topic_ids": [ObjectId(topic)]}
        for n, kind, topic in [
            (1, "VIDEO", T1),
            (2, "NOTE", T1),
            (3, "PAPER", T1),
            (4, "BOOK", T2),
            (5, "NOTE", T3),
            (6, "NOTE", T4),
        ]
    ]
    opened = {f"{2:024x}"}
    picked = rec.cold_start_select([T1, T2, T3, T4], docs, opened)
    assert [(t, r[-1]) for t, r in picked] == [
        (T1, "3"),
        (T1, "1"),
        (T2, "4"),
        (T3, "5"),
        (T4, "6"),
    ]
