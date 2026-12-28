"""Read the two public datasets, map their labels, group near-duplicates and split.

The datasets stay outside Git. Sources, licences and the mapping: PLAN.md.
"""

import csv
import hashlib
import json
import random
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from app.services import news_feed

SEED = 20261227
HUFFPOST_CAP = 3000
DUPLICATE_COSINE = 0.6
TEST_SHARE = 0.20
NOT_RELEVANT = "NOT_RELEVANT"

_OURS_TO_HUFFPOST = {
    "ECONOMY": ("BUSINESS",),
    "ENVIRONMENT": ("ENVIRONMENT", "GREEN"),
    "SCIENCE_TECH": ("SCIENCE", "TECH"),
    "GOVERNANCE": ("POLITICS",),
    "INTERNATIONAL": ("WORLD NEWS", "THE WORLDPOST", "WORLDPOST"),
    NOT_RELEVANT: (
        "SPORTS",
        "ENTERTAINMENT",
        "COMEDY",
        "STYLE",
        "STYLE & BEAUTY",
        "FOOD & DRINK",
        "TASTE",
        "TRAVEL",
        "WEDDINGS",
        "DIVORCE",
        "PARENTING",
        "PARENTS",
        "HOME & LIVING",
        "WELLNESS",
        "HEALTHY LIVING",
        "WEIRD NEWS",
        "CRIME",
    ),
}
HUFFPOST = {section: ours for ours, names in _OURS_TO_HUFFPOST.items() for section in names}

# MN-DS level 1 topics, lower case. Politics and crime are decided by level 2.
MNDS_LEVEL_1 = {
    "economy, business and finance": "ECONOMY",
    "labour": "ECONOMY",
    "environment": "ENVIRONMENT",
    "science and technology": "SCIENCE_TECH",
    "conflict, war and peace": "INTERNATIONAL",
    "politics": "GOVERNANCE",
    "sport": NOT_RELEVANT,
    "arts, culture, entertainment and media": NOT_RELEVANT,
    "lifestyle and leisure": NOT_RELEVANT,
    "human interest": NOT_RELEVANT,
    "crime, law and justice": NOT_RELEVANT,
    "disaster, accident and emergency incident": NOT_RELEVANT,
}
MNDS_LEVEL_2 = {
    "international relations": "INTERNATIONAL",
    "law": "GOVERNANCE",
    "justice": "GOVERNANCE",
    "judiciary": "GOVERNANCE",
}


@dataclass(frozen=True)
class Example:
    key: str
    source: str  # "huffpost" or "mnds"
    title: str
    text: str  # what the model reads: title, a full stop, the excerpt
    label: str
    year: str


def item_text(title: str, excerpt: str | None) -> str:
    """The same text the import scores (`news_import._store`)."""
    return f"{title}. {excerpt or ''}"


def mnds_label(level_1: str, level_2: str) -> str | None:
    first, second = level_1.strip().lower(), level_2.strip().lower()
    if first in ("politics", "crime, law and justice") and second in MNDS_LEVEL_2:
        return MNDS_LEVEL_2[second]
    return MNDS_LEVEL_1.get(first)


def _example(key: str, source: str, title: str, body: str, label: str, year: str) -> Example | None:
    title = news_feed.clean_text(title)
    # The first part is plenty for a 300-character excerpt, and keeps long articles quick.
    excerpt = news_feed.excerpt((body or "")[:3000])
    if not title or excerpt is None:
        return None
    return Example(key, source, title, item_text(title, excerpt), label, year)


def read_huffpost(path: Path, cap: int = HUFFPOST_CAP) -> list[Example]:
    by_label: dict[str, list[Example]] = defaultdict(list)
    with path.open(encoding="utf-8") as handle:
        for number, line in enumerate(handle):
            row = json.loads(line)
            label = HUFFPOST.get(row["category"])
            if label is None:
                continue
            found = _example(
                f"H{number}",
                "huffpost",
                row["headline"],
                row["short_description"],
                label,
                str(row["date"])[:4],
            )
            if found:
                by_label[label].append(found)
    rng = random.Random(SEED)
    return [
        e
        for label in sorted(by_label)
        for e in rng.sample(by_label[label], min(cap, len(by_label[label])))
    ]


def read_mnds(path: Path) -> list[Example]:
    csv.field_size_limit(10_000_000)
    out = []
    with path.open(encoding="utf-8", newline="") as handle:
        for number, row in enumerate(csv.DictReader(handle)):
            label = mnds_label(row["category_level_1"], row["category_level_2"])
            if label is None:
                continue
            found = _example(
                f"M{number}", "mnds", row["title"], row["content"], label, str(row["date"])[:4]
            )
            if found:
                out.append(found)
    return out


def group(examples: Sequence[Example], cosine: float = DUPLICATE_COSINE) -> list[int]:
    """Story group per example: same normalised title, or a TF-IDF cosine at or above the limit."""
    from sklearn.feature_extraction.text import TfidfVectorizer

    parent = list(range(len(examples)))

    def root(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    def join(a: int, b: int) -> None:
        a, b = root(a), root(b)
        parent[max(a, b)] = min(a, b)

    seen: dict[str, int] = {}
    for i, example in enumerate(examples):
        title = news_feed.normalize_title(example.title)
        if title:
            join(i, seen.setdefault(title, i))
    matrix = TfidfVectorizer(stop_words="english", dtype=np.float32).fit_transform(
        [e.text for e in examples]
    )
    for start in range(0, matrix.shape[0], 500):
        near = (matrix[start : start + 500] @ matrix.T).tocoo()
        keep = near.data >= cosine
        for i, j in zip(near.row[keep] + start, near.col[keep], strict=True):
            if j > i:
                join(int(i), int(j))
    return [root(i) for i in range(len(examples))]


def in_test(examples: Sequence[Example], groups: Sequence[int]) -> list[bool]:
    """20% of the groups, chosen by a hash of the group's first item, so order does not matter."""
    limit = int(TEST_SHARE * 2**32)
    out = []
    for g in groups:
        digest = hashlib.sha256(f"{SEED}:{examples[g].key}".encode()).digest()
        out.append(int.from_bytes(digest[:4], "big") < limit)
    return out


def counts(examples: Iterable[Example]) -> dict[str, dict[str, int]]:
    table: dict[str, Counter[str]] = defaultdict(Counter)
    for e in examples:
        table[e.source][e.label] += 1
    return {source: dict(sorted(c.items())) for source, c in sorted(table.items())}
