"""Read the Pakistani headlines, New York Times and Wikipedia files, and draw the samples.

The rules are in docs/evidence/A3-news-classifier/PLAN-2.md. The files stay outside Git.
"""

import csv
import json
import random
import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import datetime
from pathlib import Path

from app.schemas.news import Category
from app.services import news_feed
from scripts.m07_classifier.data import NOT_RELEVANT, SEED, Example, _example, group

CAP = 3000
TEST_FROM = "2021-01"
TEST_ITEMS = 150
RANDOM_ITEMS = 400
RARE_ITEMS = 200
RARE = ("ECONOMY", "ENVIRONMENT", "SCIENCE_TECH")
UNLABELLED = ""

SECTIONS = {
    "Business": "ECONOMY",
    "Sport": NOT_RELEVANT,
    "World": "INTERNATIONAL",
    "Tech": "SCIENCE_TECH",
}
_STAMP = re.compile(r"\d\d \w{3}, \d{4}")
_NO_EXCERPT = re.compile(r"https?://|^Published in Dawn", re.IGNORECASE)

NYT_MAJOR = {
    **dict.fromkeys(("1", "5", "15", "18"), "ECONOMY"),
    "7": "ENVIRONMENT",
    "17": "SCIENCE_TECH",
    **dict.fromkeys(("2", "20"), "GOVERNANCE"),
    "19": "INTERNATIONAL",
    **dict.fromkeys(("23", "26", "27", "29", "30"), NOT_RELEVANT),
}
NYT_SUB = {"1204": "GOVERNANCE", "1619": "INTERNATIONAL", "1620": "INTERNATIONAL"}

_CONFLICT = "conflict"
WIKI_HEADINGS = (  # first match wins; headings vary a little over the years
    (re.compile(r"business|econom"), "ECONOMY"),
    (re.compile(r"^science"), "SCIENCE_TECH"),
    (re.compile(r"politic"), "GOVERNANCE"),
    (re.compile(r"international relations"), "INTERNATIONAL"),
    (re.compile(r"armed"), _CONFLICT),
    (re.compile(r"disaster|^sport|^arts? and"), NOT_RELEVANT),
)
_OTHER_COUNTRY = re.compile(
    r"\b(Afghan\w*|India\w*|Iran\w*|United States|U\.S\.|American|China|Chinese|Saudi|Israel\w*)\b"
)


def read_headlines(path: Path) -> list[tuple[str, Example]]:
    """(section, item) for every row with a real excerpt. `year` holds YYYY-MM.

    The file has two column orders: heading, excerpt, time, section, or section first.
    """
    out = []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = csv.reader(handle)
        next(rows)
        for number, row in enumerate(rows):
            if _STAMP.match(row[2]):
                title, body, stamp, section = row
            else:
                section, title, body, stamp = row
            found = _STAMP.match(stamp)
            if not found or not body.strip() or _NO_EXCERPT.search(body):
                continue
            month = datetime.strptime(found.group(), "%d %b, %Y").strftime("%Y-%m")
            item = _example(f"P{number}", "pakistan", title, body, UNLABELLED, month)
            if item:
                out.append((section, item))
    return out


def read_nyt(path: Path) -> list[Example]:
    out = []
    with path.open(encoding="latin-1", newline="") as handle:
        for row in csv.DictReader(handle):
            label = NYT_SUB.get(row["subtopic"]) or NYT_MAJOR.get(row["majortopic"])
            if label:
                title, body = row["title"], row["summary"]
                item = _example(f"N{row['id']}", "nyt", title, body, label, row["year"])
                if item:
                    out.append(item)
    return capped(out)


def wiki_label(heading: str, line: str) -> str | None:
    label = next((v for pattern, v in WIKI_HEADINGS if pattern.search(heading)), None)
    if label != _CONFLICT:
        return label
    if "Pakistan" not in line:
        return "INTERNATIONAL"
    return None if _OTHER_COUNTRY.search(line) else Category.PAKISTAN.value


def wiki_text(line: str) -> str:
    line = re.sub(r"\[https?:[^\]]*\]|\{\{[^}]*\}\}|<!--.*?-->|<ref.*?</ref>", " ", line)
    line = re.sub(r"\[\[(?:[^|\]]*\|)?([^\]]*)\]\]", r"\1", line)
    line = re.sub(r"'{2,}", "", line).strip("*: ")
    return re.sub(r"\s+", " ", line).strip()


def read_wikipedia(path: Path) -> list[Example]:
    """One item per news line: its first sentence is the title, the rest the excerpt."""
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        page = json.loads(line)
        heading = ""
        for number, raw in enumerate(page["text"].split("\n")):
            found = re.match(r"^(?:;|''')\s*'*([A-Z][^'*]+?)'*\s*$", raw)
            if found:
                heading = found.group(1).strip().lower()
                continue
            if not (raw.startswith("*") and re.search(r"\[https?:", raw)):
                continue
            label = wiki_label(heading, raw)
            text = wiki_text(raw)
            if label is None or len(text.split()) < 6:
                continue
            title, _, rest = text.partition(". ")
            year = page["title"].split("/")[1][:4]
            item = _example(f"W{page['revid']}-{number}", "wikipedia", title, rest, label, year)
            if item is None:  # a single sentence has no excerpt, as in a feed with titles only
                clean = news_feed.clean_text(title)
                item = Example(
                    f"W{page['revid']}-{number}", "wikipedia", clean, f"{clean}. ", label, year
                )
            out.append(item)
    return capped(out)


def capped(items: Sequence[Example], cap: int = CAP) -> list[Example]:
    by_label: dict[str, list[Example]] = defaultdict(list)
    for item in items:
        by_label[item.label].append(item)
    rng = random.Random(SEED)
    return [
        e
        for label in sorted(by_label)
        for e in rng.sample(by_label[label], min(cap, len(by_label[label])))
    ]


def draw_test(items: Sequence[Example]) -> tuple[list[Example], list[Example]]:
    """(150 test items from 2021, every 2020 item that is not a near-duplicate of one)."""
    groups = group(items)
    later = [i for i, e in enumerate(items) if e.year >= TEST_FROM]
    random.Random(SEED).shuffle(later)
    earlier = {groups[i] for i, e in enumerate(items) if e.year < TEST_FROM}
    test, used = [], set()
    for i in later:
        if len(test) == TEST_ITEMS:
            break
        if groups[i] not in earlier and groups[i] not in used:
            used.add(groups[i])
            test.append(items[i])
    return test, [e for e in items if e.year < TEST_FROM]


def draw_to_label(
    items: Sequence[Example], first_answers: Sequence[str]
) -> tuple[list[Example], list[Example]]:
    """(400 at random, 200 more whose first-model answer is a rare category), no story twice."""
    groups = group(items)
    order = list(range(len(items)))
    random.Random(SEED).shuffle(order)
    used: set[int] = set()

    def take(wanted: int, allowed: Sequence[int]) -> list[Example]:
        out = []
        for i in allowed:
            if len(out) == wanted:
                break
            if groups[i] not in used:
                used.add(groups[i])
                out.append(items[i])
        return out

    at_random = take(RANDOM_ITEMS, order)
    rare = []
    for n, label in enumerate(RARE):
        share = RARE_ITEMS // len(RARE) + (n < RARE_ITEMS % len(RARE))
        rare += take(share, [i for i in order if first_answers[i] == label])
    return at_random, rare


def draw_more(
    items: Sequence[Example],
    used: Sequence[Example],
    answers: Sequence[str],
    at_random: int,
    by_answer: dict[str, int],
) -> tuple[list[Example], list[Example]]:
    """PLAN-3: (items at random, items by the second model's top answer), none near a used one."""
    groups = group([*used, *items])
    taken = set(groups[: len(used)])
    of = groups[len(used) :]
    order = list(range(len(items)))
    random.Random(SEED + 1).shuffle(order)

    def take(wanted: int, allowed: Sequence[int]) -> list[Example]:
        out = []
        for i in allowed:
            if len(out) == wanted:
                break
            if of[i] not in taken:
                taken.add(of[i])
                out.append(items[i])
        return out

    first = take(at_random, order)
    rest = []
    for label, wanted in by_answer.items():
        rest += take(wanted, [i for i in order if answers[i] == label])
    return first, rest
