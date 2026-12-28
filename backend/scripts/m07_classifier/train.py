"""Choose and train the M07 news classifier on development items only (PLAN.md).

    uv run --group experiments python -m scripts.m07_classifier.train prepare \\
        --huffpost data.json --mnds MN-DS-news-classification.csv --work DIR
    uv run ... train candidate --work DIR --which tfidf      # these two can run side by side
    uv run ... train candidate --work DIR --which minilm     # needs the semantic group
    uv run ... train choose --work DIR

`DIR` holds dataset text: keep it outside the repository. Nothing here reads the 100 project
items, and `candidate` and `choose` load the development part only.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any

import numpy as np

from scripts.m07_classifier.data import (
    NOT_RELEVANT,
    SEED,
    Example,
    counts,
    group,
    in_test,
    read_huffpost,
    read_mnds,
)

C_GRID = (0.3, 1.0, 3.0, 10.0)
LIMITS = tuple(round(0.30 + 0.05 * i, 2) for i in range(13))  # 0.30 to 0.90
TARGET_PRECISION = 0.80
MINILM_MARGIN = 0.02
TOKEN_PATTERN = r"(?u)\b\w\w+\b"


# ---- files --------------------------------------------------------------------------------


def write_examples(path: Path, examples: Sequence[Example], groups: Sequence[int]) -> None:
    with path.open("w", encoding="utf-8") as handle:
        for example, story in zip(examples, groups, strict=True):
            handle.write(json.dumps({**asdict(example), "group": story}) + "\n")


def read_examples(path: Path) -> tuple[list[Example], list[int]]:
    rows = [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]
    groups = [row.pop("group") for row in rows]
    return [Example(**row) for row in rows], groups


def prepare(huffpost: Path, mnds: Path, work: Path) -> dict[str, Any]:
    examples = read_huffpost(huffpost) + read_mnds(mnds)
    groups = group(examples)
    held_out = in_test(examples, groups)
    for name, wanted in (("dev", False), ("test", True)):
        rows = [(e, g) for e, g, t in zip(examples, groups, held_out, strict=True) if t is wanted]
        write_examples(work / f"{name}.jsonl", [e for e, _ in rows], [g for _, g in rows])
    sizes = np.unique(groups, return_counts=True)[1]
    summary = {
        "items": len(examples),
        "story_groups": len(sizes),
        "largest_group": int(sizes.max()),
        "dev": counts(e for e, t in zip(examples, held_out, strict=True) if not t),
        "test": counts(e for e, t in zip(examples, held_out, strict=True) if t),
    }
    (work / "data_summary.json").write_text(json.dumps(summary, indent=2) + "\n")
    return summary


# ---- models -------------------------------------------------------------------------------


def vectorizer() -> Any:
    from sklearn.feature_extraction.text import TfidfVectorizer

    return TfidfVectorizer(
        lowercase=True,
        token_pattern=TOKEN_PATTERN,
        ngram_range=(1, 2),
        min_df=2,
        sublinear_tf=True,
        dtype=np.float32,
    )


def classifier(c: float) -> Any:
    from sklearn.linear_model import LogisticRegression

    return LogisticRegression(C=c, class_weight="balanced", max_iter=500, random_state=SEED)


def macro_f1(truth: Sequence[str], given: Sequence[str]) -> float:
    from sklearn.metrics import f1_score

    return float(f1_score(truth, given, average="macro"))


def suggestion_precision(
    truth: np.ndarray, given: np.ndarray, confidence: np.ndarray, limit: float
) -> tuple[int, int]:
    """(suggested categories, right ones). A NOT_RELEVANT answer is not a suggestion."""
    shown = (given != NOT_RELEVANT) & (confidence >= limit)
    return int(shown.sum()), int((shown & (given == truth)).sum())


def pick_limit(
    truth: np.ndarray,
    given: np.ndarray,
    confidence: np.ndarray,
    limits: Sequence[float] = LIMITS,
) -> float:
    """The lowest limit where at least 80% of suggestions are right, else the highest one."""
    for limit in limits:
        shown, right = suggestion_precision(truth, given, confidence, limit)
        if shown and right / shown >= TARGET_PRECISION:
            return limit
    return limits[-1]


def _features(which: str, examples: Sequence[Example], work: Path) -> Any:
    """TF-IDF is fitted inside each direction; MiniLM is frozen, so its vectors are kept."""
    if which == "tfidf":
        return None
    cached = work / "dev_minilm.npy"
    if cached.exists():
        vectors = np.load(cached, allow_pickle=False)
        if len(vectors) == len(examples):
            return vectors
    from app.ai.encoder import MiniLMEncoder

    vectors = MiniLMEncoder().encode([e.text for e in examples])
    np.save(cached, vectors)
    return vectors


def candidate(work: Path, which: str) -> dict[str, Any]:
    """Train on one source, score the other, for every C. Development items only."""
    examples, _ = read_examples(work / "dev.jsonl")
    labels = np.array([e.label for e in examples])
    source = np.array([e.source for e in examples])
    texts = np.array([e.text for e in examples], dtype=object)
    vectors = _features(which, examples, work)
    runs: dict[float, dict[str, Any]] = {c: {"f1": {}, "parts": []} for c in C_GRID}
    for train_on, score_on in (("huffpost", "mnds"), ("mnds", "huffpost")):
        a, b = np.flatnonzero(source == train_on), np.flatnonzero(source == score_on)
        if vectors is None:
            words = vectorizer()
            x_a, x_b = words.fit_transform(texts[a]), words.transform(texts[b])
        else:
            x_a, x_b = vectors[a], vectors[b]
        for c in C_GRID:
            model = classifier(c).fit(x_a, labels[a])
            chances = model.predict_proba(x_b)
            given = model.classes_[chances.argmax(axis=1)]
            runs[c]["f1"][f"{train_on}->{score_on}"] = macro_f1(labels[b], given)
            runs[c]["parts"].append((labels[b], given, chances.max(axis=1)))
    best = max(C_GRID, key=lambda c: (np.mean(list(runs[c]["f1"].values())), -c))
    truth, given, confidence = (np.concatenate(p) for p in zip(*runs[best]["parts"], strict=True))
    result = {
        "which": which,
        "c": best,
        "macro_f1": float(np.mean(list(runs[best]["f1"].values()))),
        "all": {str(c): runs[c]["f1"] for c in C_GRID},
        "limit": pick_limit(truth, given, confidence),
        "limits": {str(t): suggestion_precision(truth, given, confidence, t) for t in LIMITS},
        "items": len(truth),
    }
    (work / f"candidate_{which}.json").write_text(json.dumps(result, indent=2) + "\n")
    return result


def winner(tfidf: dict[str, Any], minilm: dict[str, Any]) -> dict[str, Any]:
    """A (TF-IDF) unless B (MiniLM) is better by the margin in the plan."""
    return minilm if minilm["macro_f1"] - tfidf["macro_f1"] >= MINILM_MARGIN else tfidf


def choose(work: Path) -> dict[str, Any]:
    """Refit the winner on every development item and save plain arrays (no pickle)."""
    chosen = winner(
        *(json.loads((work / f"candidate_{w}.json").read_text()) for w in ("tfidf", "minilm"))
    )
    examples, _ = read_examples(work / "dev.jsonl")
    labels = [e.label for e in examples]
    extra: dict[str, np.ndarray] = {}
    if chosen["which"] == "tfidf":
        words = vectorizer()
        x = words.fit_transform([e.text for e in examples])
        extra = {"terms": words.get_feature_names_out().astype(str), "idf": words.idf_}
    else:
        x = _features("minilm", examples, work)
    model = classifier(chosen["c"]).fit(x, labels)
    np.savez_compressed(
        work / "model.npz",
        kind=np.array(chosen["which"]),
        version=np.array(f"news-{chosen['which']}-1"),
        limit=np.array(chosen["limit"]),
        labels=model.classes_.astype(str),
        coef=model.coef_.astype(np.float32),
        intercept=model.intercept_.astype(np.float32),
        **extra,
    )
    return {k: chosen[k] for k in ("which", "c", "macro_f1", "limit")} | {"trained_on": len(labels)}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Train the M07 news classifier")
    steps = parser.add_subparsers(dest="step", required=True)
    first = steps.add_parser("prepare")
    first.add_argument("--huffpost", type=Path, required=True)
    first.add_argument("--mnds", type=Path, required=True)
    second = steps.add_parser("candidate")
    second.add_argument("--which", choices=("tfidf", "minilm"), required=True)
    third = steps.add_parser("choose")
    for step in (first, second, third):
        step.add_argument("--work", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.step == "prepare":
        args.work.mkdir(parents=True, exist_ok=True)
        result = prepare(args.huffpost, args.mnds, args.work)
    elif args.step == "candidate":
        result = candidate(args.work, args.which)
    else:
        result = choose(args.work)
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
