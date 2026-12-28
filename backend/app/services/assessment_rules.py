"""M09 assessment dispatch (SRS Algorithm 5.7): one frozen question + one saved answer in,
one result item out. Pure functions: no database, no clock.

Routing by the frozen snapshot `type` and its declared `assessment_mode` (FR-047). The mode
follows from the type (writing_rules.assessment_mode_for, D51); a snapshot whose mode does not
fit its type is an ERROR item, never a guess. Older essay and précis snapshots carry SEMANTIC
and still route to HUMAN_REVIEW.

- MCQ -> KEY_MATCH: full mark for the key option; 0 for another option or none (FR-048).
- SHORT -> RULE_CHECK: full mark for an accepted variant (after normalisation that keeps
  numbers and negation), or for a single number within the key's declared `tolerance` of a
  numeric variant. 0 only for a blank answer, or for a single number outside that tolerance
  (exact when none is declared). Any other unmatched answer is null (NEEDS_REVIEW): it may be
  right in other words, so it is never assumed incorrect (FR-049, Algorithm 5.7 steps 03-05).
- DESCRIPTIVE, ANALYTICAL, COMPREHENSION -> SEMANTIC_FEEDBACK: mark always null, coverage is
  advisory (BR-08). Goes through `assessment_semantic`, the T4 hook for M05.
- ESSAY, PRECIS -> HUMAN_REVIEW: mark always null, never an automatic grade (FR-051).

A mark that cannot be computed is null with an `item_status`, never a stand-in 0. The only
0s are real ones: a skipped key-based answer (Algorithm 5.7 step 01), a wrong MCQ option, or
a wrong single value against a numeric key.
"""

import logging
import re
import unicodedata
from collections.abc import Callable
from decimal import Decimal, InvalidOperation
from typing import Any

from app.services import assessment_semantic, writing_checks, writing_rules

logger = logging.getLogger(__name__)

ENGINE_VERSION = "m09-2026-12-28c"  # A1.12: declared numeric tolerance on SHORT keys
SHORT_RULE_VERSION = "short-r3"

# item_status values (stored on every result item; an addition to the ResultItem contract)
MARKED = "MARKED"
NEEDS_REVIEW = "NEEDS_REVIEW"
NOT_ANSWERED = "NOT_ANSWERED"
NOT_AUTO_GRADED = "NOT_AUTO_GRADED"
NOT_MARKED = "NOT_MARKED"  # D60: writing practice with no marking points: no mark, no feedback
ERROR = "ERROR"

SEMANTIC_TYPES = writing_rules.SEMANTIC_TYPES
HUMAN_TYPES = writing_rules.HUMAN_TYPES

_LEADING_ARTICLES = frozenset({"the", "a", "an"})
_QUOTES = str.maketrans({"‘": "'", "’": "'", "“": '"', "”": '"'})
_TOKEN = re.compile(r"-?\d+(?:[.,]\d+)*|[^\W_]+")
_INNER_DASH = re.compile(r"(?<=[^\W\d_])[-‐-―](?=[^\W\d_])")


class TransientEvaluationError(Exception):
    """A dependency (model, database) is unavailable. The worker retries the whole attempt
    (5, 15, 45 s) and then sets EVALUATION_FAILED. Never turned into a mark."""


# ---- short-answer normalisation ----------------------------------------------------------


def tokens(text: str) -> list[str]:
    """Case-folded words and numbers. Punctuation and a leading article are dropped; numbers
    and negation words ("not", "no", "never") are kept, so "not 1947" never equals "1947"."""
    folded = unicodedata.normalize("NFKC", text).translate(_QUOTES).casefold()
    folded = _INNER_DASH.sub(" ", folded.replace("'", ""))
    words = _TOKEN.findall(folded)
    if len(words) > 1 and words[0] in _LEADING_ARTICLES:
        words = words[1:]
    return words


def _number(words: list[str]) -> Decimal | None:
    if len(words) != 1:
        return None
    try:
        return Decimal(words[0].replace(",", ""))
    except InvalidOperation:
        return None


def _same(answer: list[str], variant: list[str]) -> bool:
    if answer == variant:
        return True
    a, v = _number(answer), _number(variant)
    return a is not None and v is not None and a == v


# ---- result items ------------------------------------------------------------------------


def _item(
    snapshot: dict[str, Any],
    method: str,
    item_status: str,
    mark: float | None,
    feedback: list[str],
    index_status: str = "NOT_APPLICABLE",
) -> dict[str, Any]:
    rubric_id = snapshot.get("rubric_version_id")
    return {
        "question_id": snapshot["question_id"],
        "type": snapshot["type"],
        "method": method,
        "item_status": item_status,
        "mark": mark,
        "max_mark": snapshot["max_mark"],
        "coverage_index": None,
        "rubric_version": str(rubric_id) if rubric_id is not None else None,
        "index_status": index_status,
        "concepts": [],
        "feedback": feedback,
        "resource_links": [],
    }


def _mcq(snapshot: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
    key = (snapshot.get("key") or {}).get("option_id")
    if not key:
        return _item(snapshot, "KEY_MATCH", ERROR, None, ["This question has no answer key."])
    chosen = response.get("selected_option_id")
    if chosen is None:
        return _item(snapshot, "KEY_MATCH", MARKED, 0.0, ["Not answered."])
    if chosen == key:
        return _item(snapshot, "KEY_MATCH", MARKED, float(snapshot["max_mark"]), ["Correct."])
    return _item(snapshot, "KEY_MATCH", MARKED, 0.0, ["Incorrect."])


REVIEW_FEEDBACK = (
    "Not marked automatically: your answer is not one of the accepted answers, but it may "
    "still be right in other words. It is not counted as zero. Compare it with the accepted "
    "answers."
)


def _tolerance(key: dict[str, Any]) -> Decimal | None:
    """The declared tolerance as a Decimal (from its shortest float text, so 0.01 is 0.01).
    Raises ValueError for a stored value that is not a positive finite number."""
    value = key.get("tolerance")
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError("tolerance is not a number")
    tolerance = Decimal(str(value))
    if not tolerance.is_finite() or tolerance <= 0:
        raise ValueError("tolerance is not positive")
    return tolerance


def _within(answer: list[str], variants: list[list[str]], tolerance: Decimal) -> bool:
    """A single number within the declared tolerance of a numeric variant, boundary included."""
    value = _number(answer)
    if value is None:
        return False
    numbers = [n for n in map(_number, variants) if n is not None]
    return any(abs(value - n) <= tolerance for n in numbers)


def _numeric_miss(answer: list[str], variants: list[list[str]]) -> bool:
    """A single number that no numeric variant accepts: a real wrong value. Only for a key
    with at least one numeric variant; values outside the declared tolerance (exact when none
    is declared) are wrong (Algorithm 5.7 step 03). A unit, a fraction or words ("10 N", "1/2")
    are not compared."""
    return _number(answer) is not None and any(_number(v) is not None for v in variants)


def numeric_key(key: dict[str, Any] | None) -> bool:
    """A numeric short question (Algorithm 5.7 step 03): the key declares a tolerance and every
    accepted answer is one plain number. Only these refuse a non-number on save."""
    key = key or {}
    accepted = key.get("accepted_answers") or []
    if key.get("tolerance") is None or not accepted:
        return False
    return all(isinstance(a, str) and _number(tokens(a)) is not None for a in accepted)


def single_number(text: str) -> bool:
    """True when the text is one number, as the marking reads it ("3.14", "-2", "1,947")."""
    return _number(tokens(text)) is not None


def _short(snapshot: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
    key = snapshot.get("key") or {}
    accepted = key.get("accepted_answers") or []
    variants = [v for v in (tokens(a) for a in accepted if isinstance(a, str)) if v]
    if not variants:
        message = "This question has no accepted answers."
        return _item(snapshot, "RULE_CHECK", ERROR, None, [message])
    text = response.get("answer_text")
    answer = tokens(text) if text else []
    if not answer:
        return _item(snapshot, "RULE_CHECK", MARKED, 0.0, ["Not answered."])
    try:
        tolerance = _tolerance(key)
    except ValueError:
        # Algorithm 5.7 step 03: invalid persisted input is an item error, never a mark.
        message = "This question's numeric tolerance is not valid, so it was not marked."
        return _item(snapshot, "RULE_CHECK", ERROR, None, [message])
    mark = float(snapshot["max_mark"])
    if any(_same(answer, v) for v in variants):
        return _item(snapshot, "RULE_CHECK", MARKED, mark, ["Matches an accepted answer."])
    if tolerance is not None and _within(answer, variants, tolerance):
        feedback = [f"Within the declared tolerance (± {tolerance}) of an accepted value."]
        return _item(snapshot, "RULE_CHECK", MARKED, mark, feedback)
    if _numeric_miss(answer, variants):
        if tolerance is not None:
            feedback = [f"Not within the declared tolerance (± {tolerance}) of an accepted value."]
            return _item(snapshot, "RULE_CHECK", MARKED, 0.0, feedback)
        return _item(snapshot, "RULE_CHECK", MARKED, 0.0, ["Not an accepted value."])
    # FR-049: initials, spelling variants, synonyms, corrections and idioms that are not on
    # the list are not assumed incorrect. Null until a reviewer marks it (FR-076).
    return _item(snapshot, "RULE_CHECK", NEEDS_REVIEW, None, [REVIEW_FEEDBACK])


def word_count(text: str | None) -> int:
    """The same count M03 uses for the word limit on save."""
    return writing_rules.count_words(text)


def _word_limit(snapshot: dict[str, Any]) -> int | None:
    """The limit that applied when the answer was saved (FR-013)."""
    return writing_rules.effective_word_limit(snapshot["type"], snapshot.get("word_limit"))


def _writing_check(snapshot: dict[str, Any], text: str) -> dict[str, Any]:
    """Advisory counts and layout checks (FR-051). Never a mark."""
    return writing_checks.check_writing(
        text, snapshot["type"], _word_limit(snapshot), snapshot.get("prompt")
    )


def _human(snapshot: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
    text = response.get("answer_text")
    if not word_count(text):
        return _item(snapshot, "HUMAN_REVIEW", NOT_ANSWERED, None, ["Not answered."])
    limit = _word_limit(snapshot)
    count = f"{word_count(text)} words" + (f" (limit {limit})." if limit else ".")
    label = "Essays" if snapshot["type"] == "ESSAY" else "Précis answers"
    feedback = [count, f"{label} are not graded automatically. See the writing check."]
    item = _item(snapshot, "HUMAN_REVIEW", NOT_AUTO_GRADED, None, feedback)
    return {**item, "writing_check": _writing_check(snapshot, text)}


PRACTICE_NOTE = (
    "This is writing practice. There are no marking points for it, so no mark and no AI "
    "feedback are given. Your answer is saved. Compare it with the original paper yourself."
)


def _practice(snapshot: dict[str, Any], response: dict[str, Any]) -> dict[str, Any]:
    """D60: unmarked writing practice. The writing check (word count) stays; nothing is scored."""
    text = response.get("answer_text")
    if not word_count(text):
        return _item(snapshot, "WRITING_PRACTICE", NOT_MARKED, None, ["Not answered."])
    item = _item(snapshot, "WRITING_PRACTICE", NOT_MARKED, None, [PRACTICE_NOTE])
    return {**item, "writing_check": _writing_check(snapshot, text)}


def _semantic(
    snapshot: dict[str, Any], response: dict[str, Any], final_try: bool = False
) -> dict[str, Any]:
    text = response.get("answer_text")
    pending = "VALIDATION_PENDING"
    if not word_count(text):
        return _item(snapshot, "SEMANTIC_FEEDBACK", NOT_ANSWERED, None, ["Not answered."], pending)
    # item_status and feedback are filled in by the hook.
    base = _item(snapshot, "SEMANTIC_FEEDBACK", "", None, [], pending)
    base["writing_check"] = _writing_check(snapshot, text)
    return assessment_semantic.evaluate(snapshot, text, base, final_try=final_try)


def grade_item(
    snapshot: dict[str, Any], response: dict[str, Any] | None, final_try: bool = False
) -> dict[str, Any]:
    """One result item. A malformed snapshot gives an ERROR item (mark null) without failing
    the other questions; `TransientEvaluationError` propagates so the worker retries. On the
    worker's last try (`final_try`) a failed model gives that written answer a
    FEEDBACK_UNAVAILABLE item instead, so the objective marks are still recorded."""
    response = response or {}
    kind = snapshot.get("type")
    try:
        if snapshot.get("practice_only"):
            return _practice(snapshot, response)
        if isinstance(kind, str) and not writing_rules.mode_fits(
            kind, snapshot.get("assessment_mode")
        ):
            message = "This question's marking mode does not match its type."
            return _item(snapshot, "RULE_CHECK", ERROR, None, [message])
        if kind == "MCQ":
            return _mcq(snapshot, response)
        if kind == "SHORT":
            return _short(snapshot, response)
        if kind in SEMANTIC_TYPES:
            return _semantic(snapshot, response, final_try)
        if kind in HUMAN_TYPES:
            return _human(snapshot, response)
    except (KeyError, TypeError, ValueError):
        logger.warning(
            "Question %s could not be marked", snapshot.get("question_id"), exc_info=True
        )
    fallback = {**snapshot, "type": kind, "max_mark": snapshot.get("max_mark")}
    return _item(fallback, "RULE_CHECK", ERROR, None, ["This question could not be marked."])


def grade_attempt(
    attempt: dict[str, Any],
    after_item: Callable[[], None] | None = None,
    final_try: bool = False,
) -> list[dict[str, Any]]:
    """Result items in snapshot (display) order. Responses are matched by question id.
    `after_item` runs after each question (the worker renews its lease there)."""
    responses = {r.get("question_id"): r for r in attempt.get("responses") or []}
    items = []
    for snapshot in attempt["snapshots"]:
        items.append(grade_item(snapshot, responses.get(snapshot["question_id"]), final_try))
        if after_item is not None:
            after_item()
    return items


def summarise(items: list[dict[str, Any]]) -> tuple[str, float | None]:
    """Attempt status and overall mark. COMPLETED only when every item has a mark; the total
    exists only then (FR-016: no combined total until all required marks exist)."""
    # Unmarked writing practice (D60) never holds an attempt back: it has no mark to wait for.
    counted = [item for item in items if item.get("item_status") != NOT_MARKED]
    if all(item["mark"] is not None for item in counted):
        marks = [item["mark"] for item in counted]
        return "COMPLETED", float(sum(marks)) if marks else None
    return "COMPLETED_PARTIAL", None
