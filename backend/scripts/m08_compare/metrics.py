"""E5 retrieval measures (SRS 6.8): Recall@5, MRR@5 and the share of unsupported queries
correctly refused, with their denominators, for each system and threshold.

- Recall@5: relevant IDs returned / all relevant IDs, averaged over answerable queries.
- MRR@5: 1 / rank of the first relevant ID in the top five (0 if none), same denominator.
- Rejection: unsupported queries with no result / all unsupported queries.
- False refusal: answerable queries with no result / all answerable queries (reported so
  that a high rejection bought by refusing everything is visible).

The suggestion rule was written before any run: the highest mean of Recall@5 and rejection,
then the higher MRR@5, then the threshold closest to the application's current one (the
lowest for BM25, which has none). It is a suggestion only; nothing in the app changes.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from statistics import mean

from scripts.m08_compare.data import Query

LIMIT = 5


@dataclass(frozen=True)
class Outcome:
    query_id: str
    returned: tuple[str, ...]
    scores: tuple[float, ...]
    pool_size: int
    recall5: float | None  # None for an unsupported query
    rr5: float | None
    correct_rejection: int | None  # None for an answerable query
    refused: bool


def outcome(
    query: Query, returned: Sequence[str], scores: Sequence[float], pool: set[str]
) -> Outcome:
    """Score one query's result after checking that the result is a valid one."""
    if len(returned) > LIMIT or len(set(returned)) != len(returned):
        raise ValueError(f"{query.query_id}: more than five or duplicate results")
    if not set(returned) <= pool:
        raise ValueError(f"{query.query_id}: a result is outside the published pool")
    gold = set(query.relevant)
    refused = not returned
    base = {
        "query_id": query.query_id,
        "returned": tuple(returned),
        "scores": tuple(scores),
        "pool_size": len(pool),
        "refused": refused,
    }
    if not gold:
        return Outcome(**base, recall5=None, rr5=None, correct_rejection=int(refused))
    recall = len(gold & set(returned)) / len(gold)
    rr = next((1 / i for i, key in enumerate(returned, 1) if key in gold), 0.0)
    return Outcome(**base, recall5=recall, rr5=rr, correct_rejection=None)


def _mean(values: list[float]) -> float | None:
    return round(mean(values), 4) if values else None


def summary(outcomes: Sequence[Outcome]) -> dict[str, float | int | None]:
    answerable = [o for o in outcomes if o.recall5 is not None]
    unsupported = [o for o in outcomes if o.correct_rejection is not None]
    return {
        "recall5": _mean([o.recall5 for o in answerable if o.recall5 is not None]),
        "mrr5": _mean([o.rr5 for o in answerable if o.rr5 is not None]),
        "rejection": _mean([float(o.correct_rejection or 0) for o in unsupported]),
        "false_refusal": _mean([float(o.refused) for o in answerable]),
        "n_answerable": len(answerable),
        "n_unsupported": len(unsupported),
        "max_pool": max((o.pool_size for o in outcomes), default=0),
    }


def suggest(rows: Sequence[dict], current: float | None) -> dict | None:
    """The DEV-suggested row for one system and scope, by the rule in the module docstring."""
    usable = [r for r in rows if r["recall5"] is not None and r["rejection"] is not None]
    if not usable:
        return None

    def key(row: dict) -> tuple[float, float, float]:
        balanced = (row["recall5"] + row["rejection"]) / 2
        distance = abs(row["threshold"] - current) if current is not None else row["threshold"]
        return (-round(balanced, 4), -(row["mrr5"] or 0.0), distance)

    return min(usable, key=key)
