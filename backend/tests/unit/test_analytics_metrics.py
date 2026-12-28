"""Pure M12 maths. No database."""

from datetime import UTC, date, datetime, timedelta

import pytest

from app.services.analytics_metrics import (
    ResultRow,
    day_bounds,
    method_totals,
    safe_pct,
    type_breakdown,
    week_start,
    weekly_trend,
)

MONDAY = datetime(2026, 12, 7, 6, tzinfo=UTC)


def row(
    method: str = "KEY_MATCH",
    mark: float | None = 1,
    max_mark: float | None = 1,
    *,
    question_type: str = "MCQ",
    coverage: float | None = None,
    rubric: str | None = None,
    at: datetime = MONDAY,
) -> ResultRow:
    return ResultRow(question_type, method, mark, max_mark, coverage, rubric, at)


@pytest.mark.parametrize(("num", "den", "expected"), [(0, 0, None), (0, 4, 0.0), (1, 3, 33.33)])
def test_safe_pct(num, den, expected) -> None:
    assert safe_pct(num, den) == expected


@pytest.mark.parametrize(
    ("moment", "monday"),
    [
        # Sunday 18:59 UTC is still Sunday 23:59 in Karachi: the earlier week.
        (datetime(2026, 12, 6, 18, 59, tzinfo=UTC), date(2026, 11, 30)),
        # Sunday 19:00 UTC is Monday 00:00 in Karachi: the new week.
        (datetime(2026, 12, 6, 19, 0, tzinfo=UTC), date(2026, 12, 7)),
        (datetime(2026, 12, 13, 18, 59, tzinfo=UTC), date(2026, 12, 7)),
        (datetime(2027, 1, 1, 12, tzinfo=UTC), date(2026, 12, 28)),
    ],
)
def test_weeks_start_on_monday_in_karachi(moment, monday) -> None:
    assert week_start(moment) == monday


def test_day_bounds_cover_whole_karachi_days() -> None:
    assert day_bounds(date(2026, 12, 7), date(2026, 12, 7)) == (
        datetime(2026, 12, 6, 19, tzinfo=UTC),
        datetime(2026, 12, 7, 19, tzinfo=UTC),
    )
    assert day_bounds(None, None) == (None, None)


def test_empty_input_has_no_percentages() -> None:
    totals = method_totals([])
    assert totals["objective"] == {"attempted": 0, "correct": 0, "pct": None}
    assert totals["semantic"] == {"evaluated": 0, "mean_coverage": None}
    assert totals["reviewer"] == {"reviewed": 0, "pending": 0, "mean_pct": None}
    assert type_breakdown([]) == []
    assert weekly_trend([]) == []


def test_methods_stay_separate_and_marks_are_weighted() -> None:
    totals = method_totals(
        [
            row(mark=1, max_mark=1),
            row("RULE_CHECK", 1, 5, question_type="SHORT"),
            row("HUMAN_REVIEW", 12, 20, question_type="ESSAY"),
            row("HUMAN_REVIEW", None, 20, question_type="ESSAY"),
            row("SEMANTIC_FEEDBACK", None, 20, question_type="ESSAY", coverage=0.5),
            row("SEMANTIC_FEEDBACK", None, 20, question_type="ESSAY", coverage=0.7),
        ]
    )
    assert totals["objective"] == {"attempted": 2, "correct": 1, "pct": 33.33}
    assert totals["semantic"] == {"evaluated": 2, "mean_coverage": 0.6}
    assert totals["reviewer"] == {"reviewed": 1, "pending": 1, "mean_pct": 60.0}


def test_a_semantic_mark_never_enters_a_percentage() -> None:
    rows = [row("SEMANTIC_FEEDBACK", 5, 5, question_type="ESSAY", coverage=1.0)]
    assert method_totals(rows)["objective"]["pct"] is None
    assert type_breakdown(rows)[0]["scored"] == 0
    assert weekly_trend(rows) == []


@pytest.mark.parametrize("kind", ["ESSAY", "PRECIS"])
@pytest.mark.parametrize("method", ["SEMANTIC_FEEDBACK", "PROMPT_ESTIMATE"])
def test_reviewer_only_types_cannot_show_an_ai_estimate(kind, method) -> None:
    rows = [row(method, 14, 20, question_type=kind)]
    totals = method_totals(rows)
    assert totals["guided"]["pct"] is None and totals["prompt"]["pct"] is None
    assert type_breakdown(rows)[0]["pct"] is None
    assert weekly_trend(rows) == []


def test_awaiting_review_is_activity_not_zero() -> None:
    [essay] = type_breakdown([row("HUMAN_REVIEW", None, 20, question_type="ESSAY")])
    assert essay == {
        "question_type": "ESSAY",
        "method_family": "REVIEWER",
        "attempts": 1,
        "scored": 0,
        "awaiting_review": 1,
        "pct": None,
    }


def test_trend_has_one_point_per_week_and_family_with_gaps() -> None:
    points = weekly_trend(
        [
            row(mark=1),
            row(mark=0),
            row("HUMAN_REVIEW", 3, 4, question_type="ESSAY"),
            row(mark=1, at=MONDAY + timedelta(weeks=2)),
        ]
    )
    assert [(p["week"], p["method_family"], p["n"], p["pct"]) for p in points] == [
        (date(2026, 12, 7), "OBJECTIVE", 2, 50.0),
        (date(2026, 12, 7), "REVIEWER", 1, 75.0),
        (date(2026, 12, 21), "OBJECTIVE", 1, 100.0),
    ]


def test_rubric_change_is_flagged_within_and_between_weeks() -> None:
    def essay(rubric: str, weeks: int) -> ResultRow:
        at = MONDAY + timedelta(weeks=weeks)
        return row("HUMAN_REVIEW", 5, 10, question_type="ESSAY", rubric=rubric, at=at)

    points = weekly_trend(
        [
            essay("r1", 0),
            essay("r1", 1),
            essay("r2", 2),
            essay("r2", 3),
            essay("r2", 4),
            essay("r3", 4),
        ]
    )
    assert [p["config_note"] for p in points] == [
        None,
        None,
        "RUBRIC_CHANGED",
        None,
        "RUBRIC_CHANGED",
    ]


def test_trend_is_capped_to_the_most_recent_weeks() -> None:
    points = weekly_trend([row(at=MONDAY + timedelta(weeks=i)) for i in range(110)])
    assert len(points) == 104
    assert points[0]["week"] == date(2026, 12, 7) + timedelta(weeks=6)
