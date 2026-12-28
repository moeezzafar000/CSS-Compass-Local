"""Test the keyword rules and the classifiers once on 150 person-labelled items (PLAN-2, PLAN-3).

    uv run --group experiments --group semantic python -m \\
        scripts.m07_classifier.evaluate_pakistan \\
        --items test150_unlabelled.jsonl --items-sha256 ... --labels labels.txt \\
        --first model.npz --first-sha256 ... --second model.npz --second-sha256 ... --out DIR

`--third` and `--third-sha256` add the model of PLAN-3. `labels.txt` is the line the labelling page
copies: `LABELS-150 1E 2P ...`. The output folder must not exist: a second run needs a reason. The
summary holds counts only, never text.
"""

import argparse
import json
import re
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from app.ai.news_classifier import NOT_RELEVANT, NewsClassifier
from app.services import news_categories, news_sorting
from scripts.m07_classifier.data import Example, group
from scripts.m07_classifier.evaluate import HELD, MIN_RIGHT, _checked, difference, measure

LETTERS = {
    "E": "ECONOMY",
    "V": "ENVIRONMENT",
    "S": "SCIENCE_TECH",
    "G": "GOVERNANCE",
    "I": "INTERNATIONAL",
    "P": "PAKISTAN",
    "N": NOT_RELEVANT,
}


def read_labels(text: str, items: int) -> list[str]:
    """Every item needs a label: a missing one is an error, never a guess."""
    found = re.findall(r"\b(\d+)([EVSGIPN?])(?!\w)", text.upper().replace("LABELS-150", ""))
    if [int(n) for n, _ in found] != list(range(1, items + 1)):
        raise ValueError("the labels do not run from 1 to the last item")
    missing = [n for n, letter in found if letter == "?"]
    if missing:
        raise ValueError(f"no label yet for: {', '.join(missing)}")
    return [LETTERS[letter] for _, letter in found]


def shown(suggestion: news_categories.Suggestion) -> str:
    if suggestion.category:
        return suggestion.category.value
    return NOT_RELEVANT if suggestion.flag == NOT_RELEVANT else HELD


def compare(
    labels: Sequence[str], answers: dict[str, list[str]], groups: Sequence[str]
) -> dict[str, Any]:
    """`answers` has "rules" and the models, oldest first; the plan's rule compares the last two."""
    old, new = list(answers)[-2:]
    gain = difference(labels, answers[new], answers[old], groups)
    result: dict[str, Any] = {name: measure(labels, given) for name, given in answers.items()}
    share = result[new]["right_of_suggested"]
    result[f"{new}_minus_{old}"] = gain
    result[f"{new}_minus_rules"] = difference(labels, answers[new], answers["rules"], groups)
    result[f"replace_{old}"] = gain["low"] > 0 and share is not None and share >= MIN_RIGHT
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Test the M07 news classifiers once")
    for name in ("items", "labels", "first", "second", "out"):
        parser.add_argument(f"--{name}", type=Path, required=True)
    for name in ("items", "first", "second"):
        parser.add_argument(f"--{name}-sha256", required=True)
    parser.add_argument("--third", type=Path)
    parser.add_argument("--third-sha256")
    args = parser.parse_args(argv)
    if args.out.exists():
        print(f"{args.out} exists: the test has already been run.", file=sys.stderr)
        return 2
    from app.ai.encoder import MiniLMEncoder

    lines = _checked(args.items, args.items_sha256).decode("utf-8").splitlines()
    items = [Example(**json.loads(line)) for line in lines]
    models = {n: getattr(args, f"{n}_sha256") for n in ("first", "second", "third")}
    models = {name: sha for name, sha in models.items() if getattr(args, name)}
    for name, sha in models.items():
        _checked(getattr(args, name), sha)
    labels = read_labels(args.labels.read_text(encoding="utf-8"), len(items))
    texts = [e.text for e in items]
    encoder = MiniLMEncoder()
    answers = {"rules": [shown(news_categories.score(t)) for t in texts]}
    top = {}
    for name in models:
        done = news_sorting.sort_with(NewsClassifier(getattr(args, name), encoder), texts)
        answers[name] = [shown(s.suggestion) for s in done]
        top[name] = [s.prediction.label if s.prediction else HELD for s in done]
    result = compare(labels, answers, [str(g) for g in group(items)])
    result["top_answer"] = {name: measure(labels, given) for name, given in top.items()}
    result["models"] = models
    args.out.mkdir(parents=True)
    (args.out / "results.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
