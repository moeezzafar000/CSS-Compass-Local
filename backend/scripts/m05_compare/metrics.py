"""Concept-level metrics for the M05 comparison (SRS 6.8, plan section 5, protocol D24.1).

Standard library only. Ported from the D21 kit's `score.py`, with three changes:

- an answer may have any number of concepts (the kit assumed four) and weights are
  normalised by their sum (stored rubric weights need not sum to 1);
- the built-in negation guard is applied only when the score reaches the low threshold, as
  the application does (`semantic_evaluation._match_concept`); a rubric caution rule always
  forces "uncertain", at any score;
- an answer with an input note (for example "short_answer") is not eligible for an index, as
  in the application.

Statuses: 0 missing (not detected or not assessed), 1 uncertain, 2 detected. Human labels:
0 missing or incorrect, 1 partial or uncertain, 2 sufficiently expressed. A reference
positive is label 2; a predicted positive is status 2. A metric whose denominator is 0 is
None (undefined), never 0.
"""

import math
import random
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from itertools import combinations, product
from typing import Any

MISSING, UNCERTAIN, DETECTED = 0, 1, 2
MAX_UNCERTAIN_RATIO = 0.25  # the application's EvaluatorConfig.max_uncertain_ratio
PRECISION_FLOOR = 0.80  # SRS 6.8 development condition
METHODS = ("tfidf", "minilm")

# SRS 6.8 / plan section 5 grids. E1: ordered pairs 0.05..0.95 in 0.05 steps, low < high.
GRIDS: dict[str, list[tuple[float, float]]] = {
    "tfidf": [(lo / 20, hi / 20) for lo, hi in combinations(range(1, 20), 2)],
    "minilm": [(lo, hi) for lo, hi in product((0.35, 0.45, 0.55), (0.60, 0.70, 0.80))],
}


@dataclass(frozen=True)
class ConceptRow:
    concept_id: str
    weight: float
    gold: int
    score: float | None  # None only when the answer is not supported
    caution: bool  # a rubric caution rule matched the evidence window
    negation: bool  # the evidence sentence has a negation (applies only at score >= low)


@dataclass(frozen=True)
class Answer:
    response_id: str
    author_code: str
    prompt_key: str
    family_id: str
    subject: str
    supported: bool
    input_note: bool
    concepts: dict[str, tuple[ConceptRow, ...]]  # method -> rows in concept order


def status(score: float | None, low: float, high: float, caution: bool, negation: bool) -> int:
    """The application's rule (SRS 4.9): a caution gives uncertain; detected at or above
    `high`; missing below `low`; otherwise uncertain. No score (unsupported input) is
    missing: nothing was assessed, so nothing is claimed."""
    if score is None:
        return MISSING
    if caution or (negation and score >= low):
        return UNCERTAIN
    if score >= high:
        return DETECTED
    if score < low:
        return MISSING
    return UNCERTAIN


@dataclass(frozen=True)
class Scored:
    family_id: str
    subject: str
    eligible: bool
    error: float | None  # absolute coverage error in points, eligible answers only
    pairs: tuple[tuple[int, int], ...]  # (gold, predicted) per concept


def score_answers(
    answers: Iterable[Answer], method: str, low: float, high: float, abstain: bool = True
) -> list[Scored]:
    """Statuses for every concept. `abstain=False` is E3: the same predictions without the
    uncertainty-based answer abstention; every other exclusion stays."""
    out = []
    for answer in answers:
        rows = answer.concepts[method]
        pred = [status(r.score, low, high, r.caution, r.negation) for r in rows]
        gold = [r.gold for r in rows]
        eligible = (
            answer.supported
            and not answer.input_note
            and not any(r.caution for r in rows)
            and (not abstain or pred.count(UNCERTAIN) / len(pred) <= MAX_UNCERTAIN_RATIO)
        )
        error = None
        if eligible:
            total = sum(r.weight for r in rows)
            diff = sum(
                r.weight * ((p == DETECTED) - (g == DETECTED))
                for r, p, g in zip(rows, pred, gold, strict=True)
            )
            error = abs(diff) / total * 100
        out.append(
            Scored(
                answer.family_id,
                answer.subject,
                eligible,
                error,
                tuple(zip(gold, pred, strict=True)),
            )
        )
    return out


def ratio(num: float, den: float) -> float | None:
    return num / den if den else None


def quadratic_kappa(matrix: Counter) -> float | None:
    """Quadratic weighted Cohen kappa over the ordered categories 0, 1, 2. None when it is
    undefined: no pairs, or either side uses a single category (degenerate labels)."""
    n = sum(matrix.values())
    if not n:
        return None
    rows = [sum(matrix[i, j] for j in range(3)) for i in range(3)]
    cols = [sum(matrix[j, i] for j in range(3)) for i in range(3)]
    if min(sum(v > 0 for v in rows), sum(v > 0 for v in cols)) < 2:
        return None
    expected = sum(rows[i] * cols[j] * (i - j) ** 2 for i, j in product(range(3), repeat=2))
    observed = sum(v * (i - j) ** 2 for (i, j), v in matrix.items())
    return 1 - n * observed / expected if expected else None


def summary(scored: Sequence[Scored]) -> dict[str, Any]:
    pairs = Counter(p for s in scored for p in s.pairs)
    eligible = [s for s in scored if s.eligible]
    tp = pairs[DETECTED, DETECTED]
    fp = pairs[MISSING, DETECTED] + pairs[UNCERTAIN, DETECTED]
    fn = pairs[DETECTED, MISSING] + pairs[DETECTED, UNCERTAIN]
    total = sum(pairs.values())
    eligible_pred = [g for s in eligible for g, p in s.pairs if p == DETECTED]
    errors = [s.error for s in eligible if s.error is not None]
    return {
        "answers": len(scored),
        "concepts": total,
        "tp": tp,
        "fp": fp,
        "fn": fn,
        "tn": total - tp - fp - fn,
        "precision": ratio(tp, tp + fp),
        "recall": ratio(tp, tp + fn),
        "f1": ratio(2 * tp, 2 * tp + fp + fn),
        "eligible": len(eligible),
        "eligibility": ratio(len(eligible), len(scored)),
        "eligible_precision": ratio(eligible_pred.count(DETECTED), len(eligible_pred)),
        "coverage_mae": ratio(sum(errors), len(errors)),
        "quadratic_kappa": quadratic_kappa(pairs),
        # rows: reference label 0, 1, 2; columns: missing, uncertain, detected
        "matrix": [[pairs[i, j] for j in range(3)] for i in range(3)],
    }


def by_subject(scored: Sequence[Scored]) -> dict[str, dict[str, Any]]:
    subjects = sorted({s.subject for s in scored})
    return {"all": summary(scored)} | {
        code: summary([s for s in scored if s.subject == code]) for code in subjects
    }


def _order(row: dict[str, Any]) -> tuple:
    """Highest F1, then higher eligibility, then higher high threshold, then lower low
    threshold (the protocol's predeclared final tie rule)."""
    return (row["f1"] or 0.0, row["eligibility"] or 0.0, row["high"], -row["low"])


def tune(answers: Sequence[Answer], method: str) -> dict[str, Any]:
    """Grid search on development data only. Among pairs with precision >= 0.80, take the
    highest F1 (ties above). If none qualifies, the best pair by the same order is reported
    as `qualified: False`: descriptive only, and the index stays disabled."""
    grid = []
    for low, high in GRIDS[method]:
        grid.append(
            {"low": low, "high": high, **summary(score_answers(answers, method, low, high))}
        )
    qualified = [g for g in grid if (g["precision"] or 0.0) >= PRECISION_FLOOR]
    chosen = max(qualified or grid, key=_order)
    return {
        "low": chosen["low"],
        "high": chosen["high"],
        "qualified": bool(qualified),
        "qualified_pairs": len(qualified),
        "grid": grid,
    }


def bootstrap(
    first: Sequence[Scored], second: Sequence[Scored], seed: int, draws: int = 1000
) -> dict[str, Any]:
    """Percentile 95% intervals, resampling prompt families with replacement (every answer
    of a drawn family is kept, with its multiplicity). The same draws for both methods.
    `first` is TF-IDF, `second` MiniLM; the F1 difference is second minus first."""
    rng = random.Random(seed)
    families = sorted({s.family_id for s in first})
    groups = [
        {f: [s for s in out if s.family_id == f] for f in families} for out in (first, second)
    ]
    values: dict[str, list[float]] = {
        "f1_minilm_minus_tfidf": [],
        "tfidf_mae": [],
        "minilm_mae": [],
    }
    for _ in range(draws):
        sample = rng.choices(families, k=len(families))
        a, b = (summary([s for f in sample for s in g[f]]) for g in groups)
        if a["f1"] is not None and b["f1"] is not None:
            values["f1_minilm_minus_tfidf"].append(b["f1"] - a["f1"])
        for key, part in (("tfidf_mae", a), ("minilm_mae", b)):
            if part["coverage_mae"] is not None:
                values[key].append(part["coverage_mae"])

    def interval(found: list[float]) -> dict[str, Any]:
        found = sorted(found)
        n = len(found)
        bounds = [found[math.ceil(t * n) - 1] for t in (0.025, 0.975)] if n else None
        return {"valid": n, "undefined": draws - n, "bounds": bounds}

    return {"seed": seed, "draws": draws, "families": len(families)} | {
        key: interval(found) for key, found in values.items()
    }
