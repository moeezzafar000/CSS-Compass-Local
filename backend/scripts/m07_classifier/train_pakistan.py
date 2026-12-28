"""Choose and train the second M07 news classifier (PLAN-2.md).

    uv run --group experiments --group semantic python -m scripts.m07_classifier.train_pakistan \\
        --data DIR

`DIR` is the data folder outside the repository. It reads the labelled sample and the training
sources only. The 150 test items are read for their text alone, to drop near-duplicates.
"""

import argparse
import hashlib
import json
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

import numpy as np

from app.schemas.news import Category
from app.services import news_categories
from scripts.m07_classifier.data import NOT_RELEVANT, SEED, Example, counts, group
from scripts.m07_classifier.pakistan import SECTIONS, capped, read_nyt, read_wikipedia
from scripts.m07_classifier.train import (
    C_GRID,
    LIMITS,
    classifier,
    macro_f1,
    pick_limit,
    read_examples,
    suggestion_precision,
)

FOLDS = 5
JOBS = 4
WEIGHTS = (1, 5, 20)
TIE = 0.005
SOURCES = {  # fewest first
    "a": (),
    "b": ("huffpost", "mnds"),
    "c": ("huffpost", "mnds", "nyt", "wikipedia"),
    "d": ("huffpost", "mnds", "nyt", "wikipedia", "sections"),
}


def load(path: Path) -> list[Example]:
    return [Example(**json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines()]


def folds(groups: Sequence[int]) -> np.ndarray:
    """A fold per item; a story group is never split."""
    order = np.random.default_rng(SEED).permutation(sorted(set(groups)))
    place = {g: i % FOLDS for i, g in enumerate(order)}
    return np.array([place[g] for g in groups])


def held_for_pakistan(texts: Sequence[str], given: np.ndarray) -> np.ndarray:
    """INTERNATIONAL answers about a text with a word from the PAKISTAN dictionary."""
    return np.array(
        [
            g == Category.INTERNATIONAL and bool(news_categories.mentions(t, Category.PAKISTAN))
            for t, g in zip(texts, given, strict=True)
        ]
    )


def encode(items: Sequence[Example], cache: Path) -> np.ndarray:
    """MiniLM is frozen, so vectors are kept, under a digest of the texts."""
    digest = hashlib.sha256("\n".join(e.text for e in items).encode()).hexdigest()[:16]
    path = cache / f"minilm_{digest}.npy"
    if path.exists():
        return np.load(path, allow_pickle=False)
    from app.ai.encoder import MiniLMEncoder

    vectors = MiniLMEncoder().encode([e.text for e in items])
    np.save(path, vectors)
    return vectors


def better(new: dict[str, Any], old: dict[str, Any] | None) -> bool:
    """Options run from fewest sources and smallest weight, so a tie keeps the earlier one."""
    return old is None or new["macro_f1"] > old["macro_f1"] + TIE


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train the second M07 news classifier")
    parser.add_argument("--data", type=Path, required=True)
    data = parser.parse_args(argv).data
    work = data / "work2"

    chosen_at_random = load(work / "label_random400_labelled.jsonl")
    ours = chosen_at_random + load(work / "label_rare200_labelled.jsonl")
    test = load(work / "test150_unlabelled.jsonl")
    known = {e.key for e in ours}
    sections = json.loads((work / "sections.json").read_text())
    weak = [
        Example(e.key, "sections", e.title, e.text, SECTIONS[sections[e.key]], e.year)
        for e in load(work / "early.jsonl")
        if sections[e.key] in SECTIONS and e.key not in known
    ]
    others = (
        read_examples(data / "work" / "dev.jsonl")[0]
        + read_nyt(data / "nytfront" / "nyt_front.csv")
        + read_wikipedia(data / "wikipedia" / "pages.jsonl")
        + capped(weak)
    )
    # A training item close to a labelled or a test item would make the scores look too good.
    groups = group([*ours, *test, *others])
    n, m = len(ours), len(ours) + len(test)
    taken = set(groups[:m])
    others = [e for e, g in zip(others, groups[m:], strict=True) if g not in taken]
    if set(groups[:n]) & set(groups[n:m]):
        raise ValueError("a labelled item is a near-duplicate of a test item")

    x_ours, x_others = encode(ours, work), encode(others, work)
    y_ours, y_others = (np.array([e.label for e in items]) for items in (ours, others))
    source = np.array([e.source for e in others])
    fold = folds(groups[:n])
    scored = np.arange(n) < len(chosen_at_random)
    texts = [e.text for e in ours]

    def fit(wanted: tuple[str, ...], weight: int, c: float, rows: np.ndarray) -> Any:
        use = np.isin(source, wanted)
        x = np.concatenate([x_ours[rows], x_others[use]])
        y = np.concatenate([y_ours[rows], y_others[use]])
        weights = np.concatenate([np.full(rows.sum(), float(weight)), np.ones(use.sum())])
        return classifier(c).fit(x, y, sample_weight=weights)

    def out_of_fold(name: str, weight: int, c: float) -> tuple[np.ndarray, np.ndarray]:
        given = np.empty(n, dtype=object)
        confidence = np.zeros(n)
        for f in range(FOLDS):
            model = fit(SOURCES[name], weight, c, fold != f)
            chances = model.predict_proba(x_ours[fold == f])
            given[fold == f] = model.classes_[chances.argmax(axis=1)]
            confidence[fold == f] = chances.max(axis=1)
        return given[scored].astype(str), confidence[scored]

    options = [
        (name, weight, c)
        for name, wanted in SOURCES.items()
        for weight in (WEIGHTS if wanted else (1,))
        for c in C_GRID
    ]
    from joblib import Parallel, delayed

    runs = Parallel(n_jobs=JOBS, prefer="threads")(delayed(out_of_fold)(*o) for o in options)
    best: dict[str, Any] | None = None
    table = []
    for (name, weight, c), (given, confidence) in zip(options, runs, strict=True):
        f1 = round(macro_f1(y_ours[scored], given), 4)
        row = {"sources": name, "weight": weight, "c": c, "macro_f1": f1}
        table.append(row)
        if better(row, best):
            best = {**row, "given": given, "conf": confidence}
    assert best is not None
    given, confidence, truth = best.pop("given"), best.pop("conf"), y_ours[scored]
    limit = pick_limit(truth, given, confidence)

    # Does holding INTERNATIONAL answers about Pakistan help this model?
    shown = (given != NOT_RELEVANT) & (confidence >= limit)
    keep = shown & ~held_for_pakistan(texts[: len(truth)], given)
    right = given == truth
    without = (int(shown.sum()), int((shown & right).sum()))
    with_rule = (int(keep.sum()), int((keep & right).sum()))
    rule = with_rule[1] >= without[1] and with_rule[1] * without[0] > without[1] * with_rule[0]

    final = fit(SOURCES[best["sources"]], best["weight"], best["c"], np.ones(n, dtype=bool))
    np.savez_compressed(
        work / "model.npz",
        kind=np.array("minilm"),
        version=np.array("news-minilm-2"),
        limit=np.array(limit),
        labels=final.classes_.astype(str),
        coef=final.coef_.astype(np.float32),
        intercept=final.intercept_.astype(np.float32),
    )
    summary = {
        "chosen": {**best, "limit": limit, "hold_international_about_pakistan": rule},
        "right_of_suggested": {"without_rule": without[::-1], "with_rule": with_rule[::-1]},
        "limits": {str(t): suggestion_precision(truth, given, confidence, t)[::-1] for t in LIMITS},
        "scored_items": int(scored.sum()),
        "labelled": counts(ours),
        "other_sources": counts(others),
        "options": table,
        "sha256": hashlib.sha256((work / "model.npz").read_bytes()).hexdigest(),
    }
    (work / "training.json").write_text(json.dumps(summary, indent=2) + "\n")
    print(json.dumps(summary, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
