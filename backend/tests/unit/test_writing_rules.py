"""FR-013: the word count, the default word limits and how each question type is marked.

The counting cases live in data/fixtures/word_count_cases.json and are hand-counted. The
frontend test (wordCount.test.ts) reads the same file, so both sides agree on every case.
"""

import json
from pathlib import Path

import pytest

from app.services import writing_rules

CASES = json.loads(
    (Path(__file__).parents[3] / "data" / "fixtures" / "word_count_cases.json").read_text(
        encoding="utf-8"
    )
)["cases"]


@pytest.mark.parametrize("case", CASES, ids=[c["name"] for c in CASES])
def test_count_words_matches_the_shared_cases(case) -> None:
    assert writing_rules.count_words(case["text"]) == case["words"]


def test_count_words_of_nothing_is_zero() -> None:
    assert writing_rules.count_words(None) == 0


@pytest.mark.parametrize("n", [1, 499, 500, 501, 599, 600, 601, 2999, 3000, 3001])
def test_count_words_at_the_boundaries(n) -> None:
    assert writing_rules.count_words("word " * n) == n
    assert writing_rules.count_words(" ".join(["word"] * n)) == n
    assert writing_rules.count_words("\n".join(["word."] * n) + "\n\n") == n


@pytest.mark.parametrize(
    ("question_type", "word_limit", "expected"),
    [
        ("DESCRIPTIVE", None, 600),
        ("ANALYTICAL", None, 600),
        ("ESSAY", None, 3000),
        ("PRECIS", None, 500),
        ("DESCRIPTIVE", 400, 400),
        ("ANALYTICAL", 250, 250),
        ("ESSAY", 1500, 1500),
        ("PRECIS", 300, 300),
        # A stored limit above the pilot maximum never raises it.
        ("DESCRIPTIVE", 900, 600),
        ("ANALYTICAL", 3000, 600),
        ("ESSAY", 5000, 3000),
        ("PRECIS", 800, 500),
        # No pilot maximum for these: only the question's own limit applies.
        ("SHORT", None, None),
        ("SHORT", 5, 5),
        ("COMPREHENSION", None, None),
        ("COMPREHENSION", 250, 250),
        ("MCQ", None, None),
        # A zero or missing limit is "not set", never "no words allowed".
        ("DESCRIPTIVE", 0, 600),
    ],
)
def test_effective_word_limit(question_type, word_limit, expected) -> None:
    assert writing_rules.effective_word_limit(question_type, word_limit) == expected


@pytest.mark.parametrize(
    ("question_type", "expected"),
    [
        ("MCQ", "AUTOMATIC"),
        ("SHORT", "AUTOMATIC"),
        ("DESCRIPTIVE", "FEEDBACK_ONLY"),
        ("ANALYTICAL", "FEEDBACK_ONLY"),
        ("COMPREHENSION", "FEEDBACK_ONLY"),
        ("ESSAY", "REVIEWER"),
        ("PRECIS", "REVIEWER"),
    ],
)
def test_marking_mode_follows_the_assessment_table(question_type, expected) -> None:
    assert writing_rules.marking_mode_for(question_type) == expected
