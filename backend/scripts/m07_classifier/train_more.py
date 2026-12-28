"""Train the third M07 news classifier on more labelled Pakistani items (PLAN-3.md).

    uv run --group experiments --group semantic python -m scripts.m07_classifier.train_more \\
        --data DIR

It reads `work3/*_labelled.jsonl` in the data folder outside the repository. The new test items are
read for their text alone, to be sure no training item repeats one.
"""

import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from scripts.m07_classifier.data import counts, group
from scripts.m07_classifier.train import (
    C_GRID,
    classifier,
    macro_f1,
    pick_limit,
    suggestion_precision,
)
from scripts.m07_classifier.train_pakistan import FOLDS, better, encode, folds, load

WEIGHTS = (1, 3, 5)  # of the items a person labelled
LIMITS = tuple(round(0.20 + 0.05 * i, 2) for i in range(15))  # 0.20 to 0.90
# name -> drawn at random, so scored
FILES = {
    "random400": True,
    "random500": True,
    "ahmed150": True,
    "rare200": False,
    "more700": False,
}


def out_of_fold(
    x: np.ndarray, y: np.ndarray, weights: np.ndarray, fold: np.ndarray, c: float
) -> tuple[np.ndarray, np.ndarray]:
    given = np.empty(len(y), dtype=object)
    confidence = np.zeros(len(y))
    for f in range(FOLDS):
        train, held = fold != f, fold == f
        model = classifier(c).fit(x[train], y[train], sample_weight=weights[train])
        chances = model.predict_proba(x[held])
        given[held] = model.classes_[chances.argmax(axis=1)]
        confidence[held] = chances.max(axis=1)
    return given.astype(str), confidence


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train the third M07 news classifier")
    parser.add_argument("--data", type=Path, required=True)
    work = parser.parse_args(argv).data / "work3"

    parts = {name: load(work / f"{name}_labelled.jsonl") for name in FILES}
    items = [e for part in parts.values() for e in part]
    origin = np.array([name for name, part in parts.items() for _ in part])
    test = load(work / "test150b_unlabelled.jsonl")
    groups = group([*items, *test])
    n = len(items)
    if set(groups[:n]) & set(groups[n:]):
        raise ValueError("a training item is a near-duplicate of a test item")

    x = encode(items, work)
    y = np.array([e.label for e in items])
    fold = folds(groups[:n])
    scored = np.isin(origin, [name for name, at_random in FILES.items() if at_random])

    def weights(person: int) -> np.ndarray:
        return np.where(origin == "ahmed150", float(person), 1.0)

    best: dict[str, Any] | None = None
    table = []
    for weight in WEIGHTS:
        for c in C_GRID:
            given, confidence = out_of_fold(x, y, weights(weight), fold, c)
            f1 = round(macro_f1(y[scored], given[scored]), 4)
            row = {"weight": weight, "c": c, "macro_f1": f1}
            table.append(row)
            if better(row, best):
                best = {**row, "given": given, "conf": confidence}
    assert best is not None
    given, confidence = best.pop("given"), best.pop("conf")
    truth, answers, sure = y[scored], given[scored], confidence[scored]
    limit = pick_limit(truth, answers, sure, LIMITS)

    final = classifier(best["c"]).fit(x, y, sample_weight=weights(best["weight"]))
    np.savez_compressed(
        work / "model.npz",
        kind=np.array("minilm"),
        version=np.array("news-minilm-3"),
        limit=np.array(limit),
        labels=final.classes_.astype(str),
        coef=final.coef_.astype(np.float32),
        intercept=final.intercept_.astype(np.float32),
    )
    shown = scored & (confidence >= limit)
    summary = {
        "chosen": {**best, "limit": limit},
        "limits": {str(t): suggestion_precision(truth, answers, sure, t)[::-1] for t in LIMITS},
        "scored_items": int(scored.sum()),
        "per_label": {
            str(label): {
                "labelled": int((scored & (y == label)).sum()),
                "given": int((shown & (given == label)).sum()),
                "right": int((shown & (given == label) & (y == label)).sum()),
            }
            for label in final.classes_
        },
        "labelled": {name: counts(part) for name, part in parts.items()},
        "options": table,
        "sha256": hashlib.sha256((work / "model.npz").read_bytes()).hexdigest(),
    }
    (work / "training.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
