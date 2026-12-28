"""API-21 GET /me/analytics on a real `_test` database."""

from datetime import UTC, datetime, timedelta

import pytest
from bson import ObjectId
from pymongo.errors import ServerSelectionTimeoutError

from app.repositories import analytics
from tests.analytics_samples import reset
from tests.conftest import EMAIL
from tests.factories.learning import (
    OTHER_SUBJECT,
    SUBJECT,
    T1,
    T2,
    make_marked_attempt,
    make_topic,
    question,
)

URL = "/api/v1/me/analytics"
WEEK_1 = datetime(2026, 12, 7, 6, tzinfo=UTC)
WEEK_3 = WEEK_1 + timedelta(weeks=2)


@pytest.fixture
def user_id(db, signed_in) -> ObjectId:
    reset(db)
    make_topic(db, T1, order=1)
    make_topic(db, T2, order=2)
    return db.users.find_one({"email_normalized": EMAIL})["_id"]


def item(n: int, mark, *, kind="MCQ", topic=T1, max_mark=1, method="KEY_MATCH", coverage=None):
    return {
        "question_id": question(n),
        "type": kind,
        "topic_ids": [topic],
        "max_mark": max_mark,
        "mark": mark,
        "method": method,
        "coverage_index": coverage,
    }


def essay(n: int, mark, method="HUMAN_REVIEW", coverage=None):
    return item(n, mark, kind="ESSAY", topic=T2, max_mark=20, method=method, coverage=coverage)


@pytest.fixture
def mixed(db, user_id) -> ObjectId:
    """Three MCQs, one reviewed essay, one pending essay and one advisory index."""
    make_marked_attempt(db, user_id, [item(1, 1), item(2, 1), item(3, 0)], submitted_at=WEEK_1)
    make_marked_attempt(
        db,
        user_id,
        [essay(4, 12), essay(5, None), essay(6, None, "SEMANTIC_FEEDBACK", 0.4)],
        status="COMPLETED_PARTIAL",
        submitted_at=WEEK_3,
    )
    return user_id


def test_requires_a_session(client) -> None:
    assert client.get(URL).status_code == 401


def test_admin_is_403(client, admin) -> None:
    response = client.get(URL)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_new_student_has_no_data_rather_than_zeros(private_result, client, user_id) -> None:
    body = private_result(client.get(URL).json())
    assert body["empty"] is True
    assert body["by_method"]["objective"]["pct"] is None
    assert body["by_method"]["semantic"]["mean_coverage"] is None
    assert body["by_method"]["reviewer"]["mean_pct"] is None
    assert body["by_topic"] == body["by_type"] == body["over_time"] == []


def test_methods_are_reported_separately(private_result, client, mixed) -> None:
    body = private_result(client.get(URL).json())
    assert body["empty"] is False
    objective = body["by_method"]["objective"]
    assert (objective["attempted"], objective["correct"], objective["pct"]) == (3, 2, 66.67)
    reviewer = body["by_method"]["reviewer"]
    assert (reviewer["reviewed"], reviewer["pending"], reviewer["mean_pct"]) == (1, 1, 60.0)
    semantic = body["by_method"]["semantic"]
    assert (semantic["evaluated"], semantic["mean_coverage"]) == (1, 0.4)
    assert "readiness" not in str(body).lower()


def test_topics_follow_the_shared_rule(client, mixed) -> None:
    topics = client.get(URL).json()["by_topic"]
    assert topics == [
        {
            "topic_id": T1,
            "name": "Topic 1",
            "attempts": 3,
            "distinct_questions": 3,
            "pct": 66.67,
            "label": "DEVELOPING",
            "method": "OBJECTIVE",
        },
        {
            "topic_id": T2,
            "name": "Topic 2",
            "attempts": 1,
            "distinct_questions": 1,
            "pct": 60.0,
            "label": "INSUFFICIENT_EVIDENCE",
            "method": "REVIEWER",
        },
    ]


def test_repeating_a_question_adds_no_evidence(client, db, user_id) -> None:
    for hour in range(5):
        make_marked_attempt(db, user_id, [item(1, 1)], submitted_at=WEEK_1 + timedelta(hours=hour))
    [topic] = client.get(URL).json()["by_topic"]
    assert (topic["attempts"], topic["distinct_questions"]) == (5, 1)
    assert topic["label"] == "INSUFFICIENT_EVIDENCE"


def test_pending_essay_is_activity_not_a_zero(client, db, user_id) -> None:
    make_marked_attempt(db, user_id, [essay(5, None)], status="COMPLETED_PARTIAL")
    body = client.get(URL).json()
    assert body["by_type"] == [
        {
            "question_type": "ESSAY",
            "method_family": "REVIEWER",
            "attempts": 1,
            "scored": 0,
            "awaiting_review": 1,
            "pct": None,
        }
    ]
    assert body["by_method"]["reviewer"]["pending"] == 1
    assert body["by_method"]["reviewer"]["mean_pct"] is None
    assert body["by_topic"] == body["over_time"] == []
    assert body["empty"] is False


def test_only_the_latest_revision_counts(client, db, user_id) -> None:
    # The factory gives older revisions a mark of 0.
    make_marked_attempt(db, user_id, [item(1, 1)], revisions=3)
    objective = client.get(URL).json()["by_method"]["objective"]
    assert (objective["attempted"], objective["pct"]) == (1, 100.0)


@pytest.mark.parametrize("status", ["IN_PROGRESS", "SUBMITTED", "EVALUATING", "EVALUATION_FAILED"])
def test_unfinished_attempts_are_ignored(client, db, user_id, status) -> None:
    make_marked_attempt(db, user_id, [item(1, 0)], status=status)
    assert client.get(URL).json()["empty"] is True


def test_another_students_marks_never_appear(client, db, mixed) -> None:
    before = client.get(URL).json()
    make_marked_attempt(db, ObjectId(), [item(8, 0), item(9, 0)], submitted_at=WEEK_1)
    after = client.get(URL).json()
    for key in ("by_method", "by_topic", "by_type", "over_time"):
        assert after[key] == before[key]


def test_an_evaluation_pointing_at_anothers_attempt_is_ignored(client, db, user_id) -> None:
    theirs = ObjectId()
    attempt_id = make_marked_attempt(db, theirs, [item(1, 1)])
    db.evaluations.update_many({"attempt_id": attempt_id}, {"$set": {"user_id": user_id}})
    assert client.get(URL).json()["empty"] is True


def test_filters_narrow_the_results(client, db, mixed) -> None:
    make_marked_attempt(db, mixed, [item(10, 0)], subject_id=OTHER_SUBJECT, submitted_at=WEEK_1)

    def objective(**params):
        return client.get(URL, params=params).json()["by_method"]["objective"]["attempted"]

    assert objective() == 4
    assert objective(subject_id=SUBJECT) == 3
    assert objective(question_type="ESSAY") == 0
    assert objective(**{"from": "2026-12-07", "to": "2026-12-07"}) == 4
    assert objective(**{"from": "2026-12-08"}) == 0
    assert objective(to="2026-12-06") == 0


def test_filters_that_match_nothing_are_not_an_empty_history(client, mixed) -> None:
    body = client.get(URL, params={"from": "2027-01-01"}).json()
    assert body["empty"] is False
    assert body["by_type"] == []
    assert body["by_method"]["objective"]["pct"] is None


@pytest.mark.parametrize(
    "params",
    [
        {"from": "2026-12-02", "to": "2026-12-01"},
        {"from": "2025-01-01", "to": "2026-12-01"},
        {"to": "soon"},
        {"subject_id": "abc"},
        {"question_type": "FOO"},
        {"user_id": "0" * 24},
    ],
)
def test_bad_queries_are_422(client, user_id, params) -> None:
    response = client.get(URL, params=params)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_trend_keeps_methods_apart_and_marks_a_rubric_change(private_result, client, db, user_id) -> None:
    for submitted_at, rubric, n in ((WEEK_1, "r1", 4), (WEEK_3, "r2", 5)):
        attempt_id = make_marked_attempt(db, user_id, [essay(n, 10)], submitted_at=submitted_at)
        db.evaluations.update_many(
            {"attempt_id": attempt_id}, {"$set": {"result_items.0.rubric_version": rubric}}
        )
    make_marked_attempt(db, user_id, [item(1, 1)], submitted_at=WEEK_3)
    points = private_result(client.get(URL).json())["over_time"]
    assert [(p["week"], p["method_family"], p["pct"], p["config_note"]) for p in points] == [
        ("2026-12-07", "REVIEWER", 50.0, None),
        ("2026-12-21", "OBJECTIVE", 100.0, None),
        ("2026-12-21", "REVIEWER", 50.0, "RUBRIC_CHANGED"),
    ]


def test_database_failure_is_503_not_zeros(client, user_id, monkeypatch) -> None:
    def fail(*_args, **_kwargs):
        raise ServerSelectionTimeoutError("down")

    monkeypatch.setattr(analytics, "find_result_rows", fail)
    response = client.get(URL)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "DEPENDENCY_UNAVAILABLE"


def _winning_stages(plan) -> list[str]:
    """Stage names inside every winningPlan (the layout differs between 6.0 and 8.0)."""

    def stages(node) -> list[str]:
        if isinstance(node, dict):
            own = [node["stage"]] if "stage" in node else []
            return own + [s for v in node.values() for s in stages(v)]
        if isinstance(node, list):
            return [s for v in node for s in stages(v)]
        return []

    if isinstance(plan, dict):
        if "winningPlan" in plan:
            return stages(plan["winningPlan"])
        return [s for v in plan.values() for s in _winning_stages(v)]
    if isinstance(plan, list):
        return [s for v in plan for s in _winning_stages(v)]
    return []


def test_student_query_uses_an_index_on_evaluations(db, mixed) -> None:
    command = {
        "aggregate": "evaluations",
        "pipeline": analytics.result_rows_pipeline(mixed),
        "cursor": {},
    }
    stages = _winning_stages(db.command("explain", command, verbosity="queryPlanner"))
    assert "IXSCAN" in stages
    assert "COLLSCAN" not in stages


def test_writing_marks_are_separate_from_coverage_and_topic_evidence(client, db, user_id):
    sunday = datetime(2026, 12, 6, 18, 59, tzinfo=UTC)
    make_marked_attempt(db, user_id, [item(10, 8, max_mark=10)], submitted_at=sunday)
    make_marked_attempt(db, user_id, [
        item(11, 15, kind="DESCRIPTIVE", topic=T2, max_mark=20, method="SEMANTIC_FEEDBACK"),
        item(12, 16, kind="ANALYTICAL", topic=T2, max_mark=20, method="PROMPT_ESTIMATE"),
    ], submitted_at=sunday + timedelta(minutes=1))
    body = client.get(URL).json()
    assert (body["attempts"], body["answers"]) == (2, 3)
    assert [(p["week"], p["method_family"], p["pct"]) for p in body["over_time"]] == [
        ("2026-11-30", "OBJECTIVE", 80), ("2026-12-07", "SEMANTIC", 75),
        ("2026-12-07", "PROMPT", 80)]
    assert body["by_subject"][0]["by_method"]["guided"]["pct"] == 75
    assert body["by_method"]["prompt"]["pct"] == 80
    assert len(body["by_topic"]) == 1
    assert client.get(URL).json()["answers"] == 3
