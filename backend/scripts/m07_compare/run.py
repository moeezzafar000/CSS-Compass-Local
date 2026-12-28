"""How often the app's own news sorting (M07) agrees with a set of labels, DEV items only.

    uv run python -m scripts.m07_compare.run --labels labels.csv --sha256 <digest> \\
        --labeller ai --out m07_run

The app has no "relevant or not" output. It either suggests one category or holds the item for
an admin (WEAK or AMBIGUOUS). So, decided before the first run:

- main view: the app counts as "relevant" when it suggests a category. A held item is not a
  rejection, only "no suggestion", and is reported as such;
- loose view, for diagnosis only: the app counts as "relevant" when any dictionary word
  matched, and its leading category is the one with the most matched weight (a tie has none).
  The app never shows this view to anybody.

The text scored is the one the import scores: title, a full stop, then the excerpt. Nothing is
tuned and no database is used. With `--labeller ai` the result is agreement between two
programs. It is not accuracy, and the output says so.

`summary.json` and `summary.md` hold counts only. `items.csv` holds titles, so keep it out of
Git. The output folder must not exist yet.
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

from app.schemas.news import Category
from app.services import news_categories

CATEGORIES = tuple(c.value for c in Category)
HELD = "HELD"
NONE = "NONE"
ITEM_COLUMNS = (
    "item_id",
    "title",
    "excerpt",
    "label_relevant",
    "label_category",
    "app_suggestion",
    "app_flag",
    "app_score",
    "matched_words",
    "loose_category",
)
BANNERS = {
    "ai": "AGREEMENT WITH AI LABELS, NOT ACCURACY. The labels were made by an AI, not by a "
    "person. The texts are short descriptions written for the study, not real headlines.",
    "synthetic": "SYNTHETIC OUTPUT for checking the tool only. Not a result.",
}


class DataError(ValueError):
    """The label file cannot be used as it is."""


@dataclass(frozen=True)
class Item:
    item_id: str
    title: str
    excerpt: str
    relevant: bool
    category: str | None


@dataclass(frozen=True)
class Outcome:
    item: Item
    suggested: str | None
    flag: str | None
    score: float
    matched: tuple[str, ...]
    leading: str | None  # loose view only


def load(path: Path, sha256: str | None = None) -> list[Item]:
    """Read labels, refusing a changed file, any row that is not DEV, and bad labels."""
    raw = path.read_bytes()
    if sha256 is not None and hashlib.sha256(raw).hexdigest() != sha256.lower():
        raise DataError("The label file does not match the locked SHA-256.")
    items: list[Item] = []
    for row in csv.DictReader(raw.decode("utf-8-sig").splitlines()):
        key = row["item_id"]
        if row["split"] != "DEV":
            raise DataError(f"{key}: only DEV items may be used.")
        relevant, category = row["ai_relevant"], row["ai_category"]
        if relevant not in ("0", "1"):
            raise DataError(f"{key}: relevant must be 0 or 1.")
        if (relevant == "1") != (category in CATEGORIES) or (relevant == "0" and category):
            raise DataError(f"{key}: a relevant item needs one category, any other item none.")
        items.append(Item(key, row["title"], row["excerpt"], relevant == "1", category or None))
    if not items or len({i.item_id for i in items}) != len(items):
        raise DataError("The file is empty or repeats an item_id.")
    return items


def leading_category(text: str) -> str | None:
    """The category with the most matched weight, or None for no match or a tie."""
    lowered = text.lower()
    weights = {
        category.value: sum(w for _, w, rx in patterns if rx.search(lowered))
        for category, patterns in news_categories._PATTERNS.items()
    }
    top = max(weights.values())
    best = [c for c, w in weights.items() if w == top]
    return best[0] if top and len(best) == 1 else None


def sort_items(items: Sequence[Item]) -> list[Outcome]:
    """Run the app's own scoring on the text its import would score."""
    out = []
    for item in items:
        text = f"{item.title}. {item.excerpt}"
        found = news_categories.score(text)
        out.append(
            Outcome(
                item,
                found.category.value if found.category else None,
                found.flag,
                found.score,
                tuple(found.matched_terms),
                leading_category(text),
            )
        )
    return out


def binary(pairs: Sequence[tuple[bool, bool]]) -> dict[str, Any]:
    """Counts and agreement for (label, app) pairs. An undefined ratio is None, never 0."""
    counts = Counter(pairs)
    both, neither = counts[True, True], counts[False, False]
    label_only, app_only = counts[True, False], counts[False, True]
    n = len(pairs)
    agree = (both + neither) / n
    label_yes, app_yes = (both + label_only) / n, (both + app_only) / n
    chance = label_yes * app_yes + (1 - label_yes) * (1 - app_yes)
    return {
        "items": n,
        "both_relevant": both,
        "both_not": neither,
        "label_only": label_only,
        "app_only": app_only,
        "agreement": agree,
        "kappa": (agree - chance) / (1 - chance) if chance < 1 else None,
    }


def category_table(rows: Sequence[tuple[str, str]]) -> dict[str, dict[str, int]]:
    """Rows are the label's category, columns what the app gave."""
    counts = Counter(rows)
    columns = [*CATEGORIES, *sorted({b for _, b in rows} - set(CATEGORIES))]
    return {a: {b: counts[a, b] for b in columns} for a in CATEGORIES}


def _view(outcomes: Sequence[Outcome], loose: bool) -> dict[str, Any]:
    def says_yes(o: Outcome) -> bool:
        return bool(o.matched) if loose else o.suggested is not None

    def given(o: Outcome) -> str:
        return (o.leading or NONE) if loose else (o.suggested or HELD)

    relevant = [o for o in outcomes if o.item.relevant]
    table = category_table([(o.item.category or "", given(o)) for o in relevant])
    named = [o for o in relevant if given(o) in CATEGORIES]
    same = [o for o in named if given(o) == o.item.category]
    return {
        "relevance": binary([(o.item.relevant, says_yes(o)) for o in outcomes]),
        "category": {
            "relevant_items": len(relevant),
            "app_named_a_category": len(named),
            "same_category": len(same),
            "per_category": {
                c: {"labelled": sum(table[c].values()), "same": table[c][c]} for c in CATEGORIES
            },
            "table": table,
        },
    }


def summarise(outcomes: Sequence[Outcome], labeller: str) -> dict[str, Any]:
    return {
        "banner": BANNERS[labeller],
        "dictionary_version": news_categories.DICTIONARY_VERSION,
        "items": len(outcomes),
        "flags": dict(Counter(o.flag or "SUGGESTED" for o in outcomes)),
        "no_word_matched": sum(not o.matched for o in outcomes),
        "highest_score": max(o.score for o in outcomes),
        "main_view": _view(outcomes, loose=False),
        "loose_view": _view(outcomes, loose=True),
    }


def _table_md(table: dict[str, dict[str, int]]) -> list[str]:
    columns = list(next(iter(table.values())))
    lines = [f"| Label | {' | '.join(columns)} |", "|---|" + "---:|" * len(columns)]
    return lines + [
        f"| {label} | {' | '.join(str(row[c]) for c in columns)} |" for label, row in table.items()
    ]


def markdown(summary: dict[str, Any]) -> str:
    lines = [f"**{summary['banner']}**", ""]
    lines += [
        f"{summary['items']} items, dictionary `{summary['dictionary_version']}`. App result: "
        + ", ".join(f"{k} {v}" for k, v in sorted(summary["flags"].items()))
        + f". No dictionary word matched in {summary['no_word_matched']} items. "
        f"Highest score {summary['highest_score']} (a suggestion needs "
        f"{news_categories.MIN_SCORE}).",
    ]
    for key, name in (("main_view", "Main view"), ("loose_view", "Loose view (diagnosis only)")):
        rel, cat = summary[key]["relevance"], summary[key]["category"]
        kappa = "undefined" if rel["kappa"] is None else f"{rel['kappa']:.2f}"
        lines += [
            "",
            f"## {name}",
            "",
            f"Relevance: agreement {rel['agreement']:.0%} ({rel['both_relevant']} both relevant, "
            f"{rel['both_not']} both not, {rel['label_only']} only the label, {rel['app_only']} "
            f"only the app), kappa {kappa}.",
            f"Category: of {cat['relevant_items']} items labelled relevant, the app named a "
            f"category for {cat['app_named_a_category']} and it was the same for "
            f"{cat['same_category']}.",
            "",
            *_table_md(cat["table"]),
        ]
    return "\n".join(lines) + "\n"


def write(outcomes: Sequence[Outcome], summary: dict[str, Any], out: Path) -> None:
    out.mkdir(parents=True)
    (out / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (out / "summary.md").write_text(markdown(summary), encoding="utf-8")
    with (out / "items.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(ITEM_COLUMNS)
        for o in outcomes:
            i = o.item
            writer.writerow(
                [i.item_id, i.title, i.excerpt, int(i.relevant), i.category or ""]
                + [o.suggested or "", o.flag or "", o.score, "; ".join(o.matched), o.leading or ""]
            )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Agreement of the app's news sorting with labels")
    parser.add_argument("--labels", type=Path, required=True)
    parser.add_argument("--sha256", help="the digest the labels were locked with")
    parser.add_argument("--labeller", choices=sorted(BANNERS), required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if args.out.exists():
        print(f"{args.out} already exists; nothing was written.", file=sys.stderr)
        return 2
    try:
        outcomes = sort_items(load(args.labels, args.sha256))
    except (DataError, KeyError, OSError) as error:
        print(f"Cannot use the label file: {error}", file=sys.stderr)
        return 2
    summary = summarise(outcomes, args.labeller)
    write(outcomes, summary, args.out)
    print(markdown(summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
