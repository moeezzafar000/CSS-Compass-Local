"""Pure M12 analytics maths (docs/modules/M12.md sections 4 and 5). No database access.

Objective marks, reviewer marks and semantic coverage stay in separate results (BR-08), and
anything with nothing behind it is None, never 0.
"""

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta, timezone

from app.schemas.recommendations import MethodGroup
from app.services.evidence import METHOD_GROUPS
from app.services.writing_rules import SEMANTIC_TYPES

# Asia/Karachi has had no daylight saving since 2009, so a fixed offset is exact for every
# attempt this app can hold, and Windows needs no extra time zone database.
KARACHI = timezone(timedelta(hours=5), "Asia/Karachi")
MAX_WEEKS = 104
PCT_DECIMALS = 2
INDEX_DECIMALS = 4

OBJECTIVE = MethodGroup.OBJECTIVE.value
REVIEWER = MethodGroup.REVIEWER.value
SEMANTIC = "SEMANTIC"
PROMPT = "PROMPT"
# The marking methods come from the shared evidence rule; M12 also counts the advisory one.
METHOD_FAMILIES = {
    **{method: group.value for method, group in METHOD_GROUPS.items()},
    "SEMANTIC_FEEDBACK": SEMANTIC,
    "PROMPT_ESTIMATE": PROMPT,
}
_FAMILY_ORDER = {OBJECTIVE: 0, REVIEWER: 1, SEMANTIC: 2, PROMPT: 3}
RUBRIC_CHANGED = "RUBRIC_CHANGED"


@dataclass(frozen=True)
class ResultRow:
    """One result item from the latest evaluation of a completed attempt."""

    question_type: str
    method: str
    mark: float | None
    max_mark: float | None
    coverage_index: float | None
    rubric_version: str | None
    submitted_at: datetime

    @property
    def family(self) -> str | None:
        return METHOD_FAMILIES.get(self.method)

    @property
    def scored(self) -> bool:
        """Has a numeric mark or practice estimate. A semantic index is never one."""
        # Legacy records can carry a semantic field on a reviewer-only essay.
        # The type must actually support practice estimates in the assessment rules.
        if self.family in (SEMANTIC, PROMPT) and self.question_type not in SEMANTIC_TYPES:
            return False
        return (
            self.family in (OBJECTIVE, REVIEWER, SEMANTIC, PROMPT)
            and self.mark is not None
            and self.max_mark is not None
            and self.max_mark > 0
        )

    @property
    def awaiting_review(self) -> bool:
        return self.family == REVIEWER and self.mark is None


def safe_pct(num: float, den: float) -> float | None:
    """num / den as a percentage, or None when there is nothing to divide by."""
    if den <= 0:
        return None
    return round(100 * num / den, PCT_DECIMALS)


def marks_pct(rows: Iterable[ResultRow]) -> float | None:
    """sum(mark) / sum(max_mark) over the scored rows, so a 5-mark item outweighs a 1-mark one."""
    scored = [row for row in rows if row.scored]
    earned = sum(min(max(row.mark, 0), row.max_mark) for row in scored)
    return safe_pct(earned, sum(row.max_mark for row in scored))


def week_start(moment: datetime) -> date:
    """The Monday of the Asia/Karachi week that holds `moment` (an aware datetime)."""
    local = moment.astimezone(KARACHI).date()
    return local - timedelta(days=local.weekday())


def day_bounds(from_: date | None, to: date | None) -> tuple[datetime | None, datetime | None]:
    """Whole Karachi days as UTC instants: `from` inclusive, the end of `to` exclusive."""

    def midnight(day: date) -> datetime:
        return datetime.combine(day, time.min, KARACHI).astimezone(UTC)

    return (
        None if from_ is None else midnight(from_),
        None if to is None else midnight(to + timedelta(days=1)),
    )


def method_totals(rows: Iterable[ResultRow]) -> dict[str, dict[str, float | int | None]]:
    rows = list(rows)
    objective = [r for r in rows if r.family == OBJECTIVE and r.scored]
    reviewed = [r for r in rows if r.family == REVIEWER and r.scored]
    indices = [
        r.coverage_index for r in rows if r.family == SEMANTIC and r.coverage_index is not None
    ]
    return {
        **{
            name: {
                "count": len(group),
                "earned": sum(min(max(r.mark, 0), r.max_mark) for r in group),
                "possible": sum(r.max_mark for r in group),
                "pct": marks_pct(group),
            }
            for name, family in (("guided", SEMANTIC), ("prompt", PROMPT))
            for group in [[r for r in rows if r.family == family and r.scored]]
        },
        "objective": {
            "attempted": len(objective),
            "correct": sum(1 for r in objective if r.mark >= r.max_mark),
            "pct": marks_pct(objective),
        },
        "semantic": {
            "evaluated": len(indices),
            "mean_coverage": round(sum(indices) / len(indices), INDEX_DECIMALS)
            if indices
            else None,
        },
        "reviewer": {
            "reviewed": len(reviewed),
            "pending": sum(1 for r in rows if r.awaiting_review),
            "mean_pct": marks_pct(reviewed),
        },
    }


def type_breakdown(rows: Iterable[ResultRow]) -> list[dict[str, object]]:
    """One row per (question type, method family). Awaiting review is activity, not a zero."""
    groups: dict[tuple[str, str], list[ResultRow]] = defaultdict(list)
    for row in rows:
        if row.family is not None:
            groups[(row.question_type, row.family)].append(row)
    ordered = sorted(groups, key=lambda key: (key[0], _FAMILY_ORDER[key[1]]))
    return [
        {
            "question_type": question_type,
            "method_family": family,
            "attempts": len(group),
            "scored": sum(1 for r in group if r.scored),
            "awaiting_review": sum(1 for r in group if r.awaiting_review),
            "pct": marks_pct(group),
        }
        for question_type, family in ordered
        for group in [groups[(question_type, family)]]
    ]


def _rubric_versions(rows: Iterable[ResultRow]) -> dict[str, set[str]]:
    versions: dict[str, set[str]] = defaultdict(set)
    for row in rows:
        if row.rubric_version is not None:
            versions[row.question_type].add(row.rubric_version)
    return versions


def weekly_trend(rows: Iterable[ResultRow], max_weeks: int = MAX_WEEKS) -> list[dict[str, object]]:
    """Points per (week, method family), oldest first. A week with no marks is simply absent.

    A point is flagged RUBRIC_CHANGED when a question type in it mixes rubric versions, or uses
    different ones from the previous point of the same family that had that type (FR-069).
    """
    groups: dict[tuple[date, str], list[ResultRow]] = defaultdict(list)
    for row in rows:
        if row.scored:
            groups[(week_start(row.submitted_at), row.family)].append(row)
    kept_weeks = set(sorted({week for week, _ in groups})[-max_weeks:])

    seen: dict[tuple[str, str], set[str]] = {}
    points = []
    for week, family in sorted(groups, key=lambda key: (key[0], _FAMILY_ORDER[key[1]])):
        group = groups[(week, family)]
        changed = False
        for question_type, versions in _rubric_versions(group).items():
            previous = seen.get((family, question_type))
            changed = changed or len(versions) > 1 or (previous not in (None, versions))
            seen[(family, question_type)] = versions
        if week in kept_weeks:
            points.append(
                {
                    "week": week,
                    "method_family": family,
                    "n": len(group),
                    "pct": marks_pct(group),
                    "config_note": RUBRIC_CHANGED if changed else None,
                }
            )
    return points
