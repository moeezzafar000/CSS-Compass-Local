"""Rules for written answers that the student screen and the server must agree on (FR-013).

- `count_words`: what counts as one word. The browser uses the same definition
  (frontend/src/features/practice/wordCount.ts); data/fixtures/word_count_cases.json holds
  hand-counted cases that both test suites read.
- `effective_word_limit`: the limit enforced on save and shown to the student.
- `marking_mode_for`: how a question type is assessed (SRS 4.9.2), shown before submission.
- `assessment_mode_for`: the declared mode stored on a question version and frozen in an
  attempt snapshot (BR-05, FR-047). It follows from the type alone (D51).
"""

import re

# Tab, line feed, vertical tab, form feed, carriage return, space, no-break space, U+1680,
# U+2000 to U+200A, U+2028, U+2029, U+202F, U+205F, U+3000 and U+FEFF. This is exactly the set
# a JavaScript `\s` matches, so a word is the same run of characters on both sides. (Python's
# `str.split()` also splits on a few control characters and not on U+FEFF, so it is not used.)
_WORD = re.compile(r"[^\t\n\v\f\r \u00a0\u1680\u2000-\u200a\u2028\u2029\u202f\u205f\u3000\ufeff]+")


def count_words(text: str | None) -> int:
    """Runs of non-whitespace characters. Punctuation, hyphens and apostrophes stay inside a
    word; a dash with spaces around it counts as a word of its own."""
    return len(_WORD.findall(text)) if text else 0


# SRS FR-013: the pilot maximums. Comprehension and short answers have none of their own.
DEFAULT_WORD_LIMITS = {"DESCRIPTIVE": 600, "ANALYTICAL": 600, "ESSAY": 3000, "PRECIS": 500}


def effective_word_limit(question_type: str, word_limit: int | None) -> int | None:
    """The stricter of the question's own limit and the pilot maximum for its type. A question
    with no limit (or an old one stored above the maximum) still gets the default."""
    default = DEFAULT_WORD_LIMITS.get(question_type)
    if not word_limit:
        return default
    return word_limit if default is None else min(word_limit, default)


# How each type is assessed (SRS Table 116; routing in services/assessment_rules.py).
SEMANTIC_TYPES = frozenset({"DESCRIPTIVE", "ANALYTICAL", "COMPREHENSION"})
HUMAN_TYPES = frozenset({"ESSAY", "PRECIS"})


def marking_mode_for(question_type: str) -> str:
    """AUTOMATIC (key match), FEEDBACK_ONLY (concept feedback, no mark) or REVIEWER (checks
    only, no automatic mark)."""
    if question_type in HUMAN_TYPES:
        return "REVIEWER"
    if question_type in SEMANTIC_TYPES:
        return "FEEDBACK_ONLY"
    return "AUTOMATIC"


# Declared assessment mode per type (SRS Table 116, BR-05). Stored on every question version
# and frozen in each attempt snapshot. Before D51 essays and précis were stored as SEMANTIC;
# `LEGACY_MODES` lists the stored values that older records may still carry for a type.
OBJECTIVE_MODE = "OBJECTIVE"
SEMANTIC_MODE = "SEMANTIC"
REVIEWER_MODE = "REVIEWER"
LEGACY_MODES = {"ESSAY": frozenset({SEMANTIC_MODE}), "PRECIS": frozenset({SEMANTIC_MODE})}


def assessment_mode_for(question_type: str) -> str:
    """OBJECTIVE (key or rule marking), SEMANTIC (concept feedback, no mark) or REVIEWER
    (task checks only; a person gives the mark)."""
    if question_type in HUMAN_TYPES:
        return REVIEWER_MODE
    if question_type in SEMANTIC_TYPES:
        return SEMANTIC_MODE
    return OBJECTIVE_MODE


def mode_fits(question_type: str, stored_mode: str | None) -> bool:
    """True when a stored mode agrees with the type: the declared one, a pre-D51 value, or none
    at all (very old snapshots did not carry it)."""
    if stored_mode is None or stored_mode == assessment_mode_for(question_type):
        return True
    return stored_mode in LEGACY_MODES.get(question_type, frozenset())
