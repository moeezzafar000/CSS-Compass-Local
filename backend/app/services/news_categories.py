"""Versioned keyword dictionaries and the relevance rule (SRS 5.1.6, FR-038, FR-039).

A category's score K = min(1, matched weight / 6). A broad term weighs 1, a specific syllabus
phrase 2; each distinct phrase counts once. A category is suggested only when K >= 0.50 and it
leads the runner-up by 0.15. Anything else is held for an admin. The score says how well the
words match the syllabus, nothing about whether the story is true.
"""

import re
from dataclasses import dataclass

from app.schemas.news import Category

DICTIONARY_VERSION = "2026-12-a"
FULL_SCORE_WEIGHT = 6.0
MIN_SCORE = 0.50
MIN_LEAD = 0.15

# (phrase, weight). Matched as whole words, case-insensitive.
DICTIONARY: dict[Category, tuple[tuple[str, int], ...]] = {
    Category.PAKISTAN: (
        ("pakistan", 1),
        ("islamabad", 1),
        ("punjab", 1),
        ("sindh", 1),
        ("balochistan", 1),
        ("khyber pakhtunkhwa", 2),
        ("gilgit", 1),
        ("kashmir", 1),
        ("karachi", 1),
        ("lahore", 1),
        ("indus", 2),
        ("cpec", 2),
        ("senate", 1),
        ("national assembly", 2),
        ("supreme court of pakistan", 2),
        ("sbp", 1),
        ("fbr", 2),
        ("pti", 1),
        ("pml-n", 2),
    ),
    Category.INTERNATIONAL: (
        ("united nations", 2),
        ("security council", 2),
        ("treaty", 1),
        ("summit", 1),
        ("diplomatic", 1),
        ("foreign minister", 2),
        ("foreign policy", 2),
        ("nato", 2),
        ("china", 1),
        ("india", 1),
        ("afghanistan", 1),
        ("iran", 1),
        ("saudi", 1),
        ("european union", 2),
        ("sanctions", 1),
        ("ceasefire", 2),
        ("bilateral", 2),
        ("sco", 1),
        ("brics", 2),
        ("embassy", 1),
    ),
    Category.ECONOMY: (
        ("economy", 1),
        ("inflation", 2),
        ("policy rate", 2),
        ("central bank", 2),
        ("budget", 1),
        ("imf", 2),
        ("gdp", 2),
        ("exports", 1),
        ("imports", 1),
        ("trade deficit", 2),
        ("remittances", 2),
        ("tax", 1),
        ("revenue", 1),
        ("stock exchange", 2),
        ("rupee", 2),
        ("debt", 1),
        ("fiscal", 2),
        ("investment", 1),
    ),
    Category.ENVIRONMENT: (
        ("climate", 1),
        ("climate change", 2),
        ("flood", 1),
        ("floods", 1),
        ("monsoon", 2),
        ("glacier", 2),
        ("emissions", 2),
        ("carbon", 1),
        ("drought", 1),
        ("heatwave", 2),
        ("biodiversity", 2),
        ("deforestation", 2),
        ("water scarcity", 2),
        ("pollution", 1),
        ("smog", 2),
        ("cop29", 2),
        ("cop30", 2),
        ("renewable", 1),
        ("environment", 1),
    ),
    Category.SCIENCE_TECH: (
        ("science", 1),
        ("technology", 1),
        ("artificial intelligence", 2),
        ("satellite", 2),
        ("space", 1),
        ("vaccine", 2),
        ("research", 1),
        ("cyber", 1),
        ("semiconductor", 2),
        ("internet", 1),
        ("telecom", 1),
        ("nuclear", 1),
        ("biotechnology", 2),
        ("startup", 1),
    ),
    Category.GOVERNANCE: (
        ("parliament", 1),
        ("constitution", 1),
        ("constitutional", 1),
        ("amendment", 2),
        ("election", 1),
        ("election commission", 2),
        ("court", 1),
        ("judiciary", 2),
        ("cabinet", 2),
        ("prime minister", 2),
        ("governance", 2),
        ("reform", 1),
        ("bill", 1),
        ("law", 1),
        ("legislation", 2),
        ("accountability", 2),
        ("police", 1),
    ),
}

_PATTERNS = {
    category: tuple(
        (phrase, weight, re.compile(rf"(?<![a-z0-9]){re.escape(phrase)}(?![a-z0-9])"))
        for phrase, weight in terms
    )
    for category, terms in DICTIONARY.items()
}


@dataclass(frozen=True)
class Suggestion:
    """The reproducible result of scoring one item."""

    category: Category | None
    score: float
    matched_terms: list[str]
    flag: str | None  # "WEAK" or "AMBIGUOUS" when no category is suggested


def mentions(text: str, category: Category) -> bool:
    """Does any dictionary phrase of this category appear in the text?"""
    lowered = text.lower()
    return any(rx.search(lowered) for _, _, rx in _PATTERNS[category])


def score(text: str) -> Suggestion:
    lowered = text.lower()
    scores: dict[Category, float] = {}
    matched: dict[Category, list[str]] = {}
    for category, patterns in _PATTERNS.items():
        hits = [(phrase, weight) for phrase, weight, rx in patterns if rx.search(lowered)]
        scores[category] = min(1.0, sum(w for _, w in hits) / FULL_SCORE_WEIGHT)
        matched[category] = [phrase for phrase, _ in hits]
    ranked = sorted(scores, key=lambda c: (-scores[c], c.value))
    best, runner_up = ranked[0], ranked[1]
    top = scores[best]
    terms = sorted({t for hits in matched.values() for t in hits})
    if top < MIN_SCORE:
        return Suggestion(None, round(top, 3), terms, "WEAK")
    if top - scores[runner_up] < MIN_LEAD:
        return Suggestion(None, round(top, 3), terms, "AMBIGUOUS")
    return Suggestion(best, round(top, 3), matched[best], None)
