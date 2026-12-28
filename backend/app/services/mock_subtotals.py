"""A1.18 (FR-052): the provisional subtotal of a mock paper, with its own denominator.

A mixed paper has marks that exist (MCQs and short answers marked by M09) and answers that
have none yet (writing waits for a reviewer, a short answer may be held for review, a model
may have failed). The subtotal adds only the marks that exist and states the marks they are
out of ("8/10 objective marks · writing unmarked"). The full total stays hidden until every
answer that counts has a mark.

Zero versus null (SRS 4.9, FR-052): a skipped objective question really scores 0, so it is in
the subtotal and its denominator. A writing answer without a mark, blank or not, is null: it
is counted as unmarked and never as 0, because no reviewer has given it any mark.
"""

from dataclasses import dataclass, field
from typing import Any

from app.schemas.mock_papers import PaperQuestionResult
from app.services import writing_rules

OBJECTIVE_TYPES = frozenset({"MCQ", "SHORT"})
WRITTEN_TYPES = writing_rules.SEMANTIC_TYPES | writing_rules.HUMAN_TYPES


@dataclass
class Tally:
    """Marks that exist and answers that have none, for one part or the whole paper."""

    marked_mark: float = 0.0
    marked_max: float = 0.0
    unmarked: int = 0
    unmarked_max: float = 0.0
    marked_types: set[str] = field(default_factory=set)
    unmarked_types: set[str] = field(default_factory=set)

    def add(self, other: "Tally") -> None:
        self.marked_mark += other.marked_mark
        self.marked_max += other.marked_max
        self.unmarked += other.unmarked
        self.unmarked_max += other.unmarked_max
        self.marked_types |= other.marked_types
        self.unmarked_types |= other.unmarked_types


def tally_section(
    section: dict[str, Any], rows: list[PaperQuestionResult], section_types: set[str]
) -> Tally:
    """Count one part. `rows` are the questions in paper order; `section_types` are the types
    of every question the part offers (counted or not)."""
    tally = Tally()
    counted_max = 0.0
    for row in rows:
        if not row.counted:
            continue
        counted_max += row.max_mark
        kind = row.type or "UNKNOWN"
        if row.mark is None:
            tally.unmarked += 1
            tally.unmarked_max += row.max_mark
            tally.unmarked_types.add(kind)
        else:
            tally.marked_mark += row.mark
            tally.marked_max += row.max_mark
            tally.marked_types.add(kind)
    # Questions the student was asked to answer but did not choose (a part that offers more
    # than it counts): the shortfall is worth what the part is worth beyond the counted ones.
    shortfall = max(0, section["attempt"] - len([r for r in rows if r.counted]))
    shortfall_max = max(0.0, float(section["max_mark"]) - counted_max)
    if shortfall and shortfall_max:
        if section_types & WRITTEN_TYPES:
            # Writing that was not written has no mark either; it is not a zero.
            tally.unmarked += shortfall
            tally.unmarked_max += shortfall_max
            tally.unmarked_types |= section_types & WRITTEN_TYPES
        else:
            # An objective question left out scores nothing, as in the exam.
            tally.marked_max += shortfall_max
    return tally


def _unmarked_phrases(types: set[str]) -> list[str]:
    phrases = []
    if types & WRITTEN_TYPES:
        phrases.append("writing unmarked")
    if "SHORT" in types:
        phrases.append("short answers awaiting review")
    if types - WRITTEN_TYPES - {"SHORT"}:
        phrases.append("other answers unmarked")
    return phrases


def summary(tally: Tally) -> str:
    """One line a student can read: the subtotal with its denominator, then what is missing."""
    if tally.marked_max > 0:
        objective = tally.marked_types <= OBJECTIVE_TYPES
        label = "objective marks" if objective else "marks so far"
        head = f"{tally.marked_mark:g}/{tally.marked_max:g} {label}"
    else:
        head = "No marks yet"
    if tally.unmarked == 0:
        return f"{head} · every answer that counts has a mark" if tally.marked_max > 0 else head
    return " · ".join([head, *_unmarked_phrases(tally.unmarked_types)])
