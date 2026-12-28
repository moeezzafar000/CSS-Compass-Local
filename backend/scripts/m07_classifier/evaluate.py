"""Run the locked classifier and the keyword rules on the two tests, once (PLAN.md).

    uv run --group experiments --group semantic python -m scripts.m07_classifier.evaluate \\
        --work DIR --labels AI-News-Labels-DEV-100.csv --labels-sha256 ... --model-sha256 ... \\
        --out DIR/results

The model runs through the app's own code (`news_sorting.sort_with`), so what is tested is what
the app would show. The output folder must not exist: a second run needs a reason. The summary
holds counts only, never text.
"""

import argparse
import csv
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.ai.news_classifier import NOT_RELEVANT, NewsClassifier
from app.schemas.news import Category
from app.services import news_categories, news_sorting
from scripts.m07_classifier.data import SEED, item_text
from scripts.m07_classifier.train import read_examples

CATEGORIES = tuple(c.value for c in Category)
HELD = "HELD"
DRAWS = 2000
MIN_RIGHT = 0.70


@dataclass(frozen=True)
class TestSet:
    name: str
    texts: list[str]
    labels: list[str]  # a category or NOT_RELEVANT
    groups: list[str]


def _checked(path: Path, sha256: str) -> bytes:
    raw = path.read_bytes()
    if hashlib.sha256(raw).hexdigest() != sha256.lower():
        raise ValueError(f"{path.name} is not the locked file")
    return raw


def load_public(path: Path) -> TestSet:
    examples, groups = read_examples(path)
    return TestSet(
        "public", [e.text for e in examples], [e.label for e in examples], [str(g) for g in groups]
    )


def load_project(raw: bytes) -> TestSet:
    rows = list(csv.DictReader(raw.decode("utf-8-sig").splitlines()))
    if any(r["split"] != "DEV" for r in rows):
        raise ValueError("only DEV items may be used")
    return TestSet(
        "project_100",
        [item_text(r["title"], r["excerpt"]) for r in rows],
        [r["ai_category"] or NOT_RELEVANT for r in rows],
        [r["story_family"] for r in rows],
    )


def ratio(a: int, b: int) -> float | None:
    """None, never 0, when there is nothing to divide by."""
    return round(a / b, 3) if b else None


def _prf(both: int, given: int, labelled: int) -> dict[str, Any]:
    return {
        "labelled": labelled,
        "given": given,
        "right": both,
        "precision": ratio(both, given),
        "recall": ratio(both, labelled),
        "f1": ratio(2 * both, given + labelled) if labelled else None,
    }


def measure(labels: Sequence[str], given: Sequence[str]) -> dict[str, Any]:
    """`given` is a category, NOT_RELEVANT or HELD for each item."""
    pairs = Counter(zip(labels, given, strict=True))
    said, truth = Counter(given), Counter(labels)
    suggested = sum(said[c] for c in CATEGORIES)
    right = sum(pairs[c, c] for c in CATEGORIES)
    relevant = len(labels) - truth[NOT_RELEVANT]
    per_category = {c: _prf(pairs[c, c], said[c], truth[c]) for c in (*CATEGORIES, NOT_RELEVANT)}
    f1 = [per_category[c]["f1"] for c in per_category if truth[c]]
    return {
        "items": len(labels),
        "suggested": suggested,
        "right": right,
        "wrong": suggested - right,
        "held": said[HELD],
        "called_not_relevant": said[NOT_RELEVANT],
        "right_of_suggested": ratio(right, suggested),
        "right_of_relevant": ratio(right, relevant),
        "macro_f1": round(float(np.mean(f1)), 3),
        "relevance": _prf(
            suggested - sum(pairs[NOT_RELEVANT, c] for c in CATEGORIES), suggested, relevant
        ),
        "per_category": per_category,
        "table": {
            a: {b: pairs[a, b] for b in (*CATEGORIES, NOT_RELEVANT, HELD)} for a in per_category
        },
    }


def difference(
    labels: Sequence[str], model: Sequence[str], rules: Sequence[str], groups: Sequence[str]
) -> dict[str, Any]:
    """Right categories, model minus rules, with a 95% interval over whole story groups."""
    totals: dict[str, int] = dict.fromkeys(groups, 0)
    for label, m, r, g in zip(labels, model, rules, groups, strict=True):
        if label != NOT_RELEVANT:
            totals[g] += (m == label) - (r == label)
    values = np.array(list(totals.values()))
    rng = np.random.default_rng(SEED)
    draws = [int(rng.choice(values, len(values)).sum()) for _ in range(DRAWS)]
    low, high = np.percentile(draws, [2.5, 97.5])
    return {"more_right": int(values.sum()), "low": float(low), "high": float(high)}


def run(test: TestSet, classifier: NewsClassifier) -> dict[str, Any]:
    done = news_sorting.sort_with(classifier, test.texts)

    def shown(s: news_categories.Suggestion) -> str:
        if s.category:
            return s.category.value
        return NOT_RELEVANT if s.flag == NOT_RELEVANT else HELD

    model = [shown(s.suggestion) for s in done]
    rules = [shown(news_categories.score(t)) for t in test.texts]
    top = [s.prediction.label if s.prediction else HELD for s in done]
    gain = difference(test.labels, model, rules, test.groups)
    result = {
        "rules": measure(test.labels, rules),
        "model": measure(test.labels, model),
        "model_top_answer": measure(test.labels, top),
        "difference": gain,
    }
    share = result["model"]["right_of_suggested"]
    result["passes"] = gain["low"] > 0 and share is not None and share >= MIN_RIGHT
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Test the M07 news classifier once")
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--labels-sha256", required=True)
    parser.add_argument("--model-sha256", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out.exists():
        print(f"{args.out} exists: the test has already been run.", file=sys.stderr)
        return 2
    from app.ai.encoder import MiniLMEncoder

    _checked(args.work / "model.npz", args.model_sha256)
    project = load_project(_checked(args.labels, args.labels_sha256))
    classifier = NewsClassifier(args.work / "model.npz", MiniLMEncoder())
    tests = [load_public(args.work / "test.jsonl"), project]
    results = {t.name: run(t, classifier) for t in tests}
    results["connect"] = all(results[t.name]["passes"] for t in tests)
    results["model"] = {
        "version": classifier.version,
        "limit": classifier.limit,
        "sha256": args.model_sha256,
        "dictionary_version": news_categories.DICTIONARY_VERSION,
    }
    args.out.mkdir(parents=True)
    (args.out / "results.json").write_text(json.dumps(results, indent=2) + "\n")
    print(json.dumps(results, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
