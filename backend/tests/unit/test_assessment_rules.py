"""M09 routing and rules (SRS Algorithm 5.7). Pure: no database."""

import pytest
from bson import ObjectId

from app.services import assessment_rules as rules


def snap(kind: str, **fields) -> dict:
    base = {"question_id": ObjectId(), "type": kind, "max_mark": 2.0, "rubric_version_id": None}
    if kind == "MCQ":
        base["key"] = {"option_id": "B"}
    elif kind == "SHORT":
        base["key"] = {"accepted_answers": ["Quaid-e-Azam", "1947", "Lahore Resolution"]}
    else:
        base.update(key={"model_answer": "x"}, word_limit=400, rubric_state="OK", rubric={"a": 1})
    base.update(fields)
    return base


def grade(kind: str, response: dict | None = None, **fields) -> dict:
    return rules.grade_item(snap(kind, **fields), response)


# ---- MCQ (FR-048) ----


def test_mcq_key_gets_full_mark_other_or_none_gets_zero() -> None:
    assert grade("MCQ", {"selected_option_id": "B"})["mark"] == 2.0
    assert grade("MCQ", {"selected_option_id": "A"})["mark"] == 0.0
    skipped = grade("MCQ", None)
    assert skipped["mark"] == 0.0 and skipped["item_status"] == rules.MARKED
    assert skipped["method"] == "KEY_MATCH"


def test_mcq_without_a_key_is_an_item_error_not_a_zero() -> None:
    item = grade("MCQ", {"selected_option_id": "B"}, key={})
    assert item["mark"] is None and item["item_status"] == rules.ERROR


# ---- SHORT (FR-049) ----


@pytest.mark.parametrize(
    "answer",
    [
        "quaid e azam",
        "  Quaid-e-Azam. ",
        "QUAID-E-AZAM!",
        "1,947",
        "1947.0",
        "the Lahore resolution",
    ],
)
def test_short_accepted_variants_after_normalisation(answer: str) -> None:
    item = grade("SHORT", {"answer_text": answer})
    assert item["mark"] == 2.0 and item["method"] == "RULE_CHECK"


def test_short_wrong_constrained_answer_is_zero() -> None:
    item = grade("SHORT", {"answer_text": "1948"})
    assert item["mark"] == 0.0 and item["item_status"] == rules.MARKED


def test_short_negation_is_never_a_match() -> None:
    item = grade("SHORT", {"answer_text": "not 1947"})
    assert item["mark"] is None and item["item_status"] == rules.NEEDS_REVIEW


def test_short_free_text_goes_to_review_not_zero() -> None:
    text = "It was the year when the subcontinent was partitioned into two states"
    item = grade("SHORT", {"answer_text": text})
    assert item["mark"] is None and item["item_status"] == rules.NEEDS_REVIEW


def test_short_blank_is_zero() -> None:
    assert grade("SHORT", {"answer_text": None})["mark"] == 0.0


# ---- A1.2: an unmatched short answer is not assumed incorrect (FR-049, Alg 5.7 step 05) ----


def short(accepted: list[str], answer: str | None) -> dict:
    return grade("SHORT", {"answer_text": answer}, key={"accepted_answers": accepted})


@pytest.mark.parametrize(
    ("accepted", "answer"),
    [
        # The A0 audit case: initials of the accepted name.
        (["Muhammad Ali Jinnah"], "M. A. Jinnah"),
        (["Muhammad Ali Jinnah"], "Jinnah"),
        # Another right name, not on the list.
        (["Muhammad Ali Jinnah"], "Quaid-e-Azam"),
        # Spelling variants.
        (["Quaid-e-Azam"], "Quaid-i-Azam"),
        (["Economic Cooperation Organisation"], "Economic Cooperation Organization"),
        # A synonym not on the list, and a wrong word: the rule check cannot tell them apart.
        (["happy", "joyful"], "cheerful"),
        (["happy", "joyful"], "sad"),
        # Grammar correction and idiom answers (the FR-049 acceptance criterion).
        (["He has been living here since 2010."], "He has lived here since 2010."),
        (["to avoid the main point"], "to beat about the bush"),
        # A number written another way, or with a unit, against a numeric key.
        (["1947"], "nineteen forty-seven"),
        (["10"], "10 newtons"),
        (["0.5"], "1/2"),
        # A number against a key that has no numeric variant.
        (["synthetic"], "1947"),
    ],
)
def test_short_unmatched_answers_go_to_review_not_zero(accepted: list[str], answer: str) -> None:
    item = short(accepted, answer)
    assert item["mark"] is None
    assert item["item_status"] == rules.NEEDS_REVIEW and item["method"] == "RULE_CHECK"
    assert any("not counted as zero" in line for line in item["feedback"])


@pytest.mark.parametrize(
    ("accepted", "answer"),
    [
        (["1947"], "1948"),
        (["10"], "12"),
        (["1,000"], "999"),
        (["0.5"], "-0.5"),
        # A text variant beside a numeric one: a different single number is still wrong.
        (["Quaid-e-Azam", "1947"], "1948"),
    ],
)
def test_short_wrong_single_number_against_a_numeric_key_is_zero(
    accepted: list[str], answer: str
) -> None:
    item = short(accepted, answer)
    assert item["mark"] == 0.0 and item["item_status"] == rules.MARKED
    assert item["feedback"] == ["Not an accepted value."]


@pytest.mark.parametrize(
    ("accepted", "answer"),
    [
        (["1947"], "not 1947"),
        (["valid"], "not valid"),
        (["not valid"], "valid"),
        (["is not valid"], "isn't valid"),
        (["never"], "always"),
    ],
)
def test_short_negation_never_matches_and_never_zeroes(accepted: list[str], answer: str) -> None:
    item = short(accepted, answer)
    assert item["mark"] is None and item["item_status"] == rules.NEEDS_REVIEW


@pytest.mark.parametrize("answer", [None, "", "   ", "...", "?!"])
def test_short_blank_or_punctuation_only_is_not_answered_zero(answer: str | None) -> None:
    item = short(["Muhammad Ali Jinnah"], answer)
    assert item["mark"] == 0.0 and item["item_status"] == rules.MARKED
    assert item["feedback"] == ["Not answered."]


def test_short_exact_match_still_gets_full_marks() -> None:
    assert short(["Muhammad Ali Jinnah"], "muhammad ali jinnah.")["mark"] == 2.0
    assert short(["1,000"], "1000")["mark"] == 2.0


def test_tokens_keep_numbers_and_negation() -> None:
    assert rules.tokens("The answer isn't 3.5") == ["answer", "isnt", "3.5"]
    assert rules.tokens("No, never!") == ["no", "never"]


# ---- written types: never an automatic mark ----


@pytest.mark.parametrize("kind", ["DESCRIPTIVE", "ANALYTICAL", "COMPREHENSION"])
def test_semantic_types_go_through_the_hook_with_null_mark(kind: str, monkeypatch) -> None:
    seen = {}

    def hook(snapshot: dict, text: str, item: dict, *, final_try: bool = False) -> dict:
        seen.update(text=text, item=item, final_try=final_try)
        return {**item, "item_status": "FEEDBACK_READY"}

    monkeypatch.setattr(rules.assessment_semantic, "evaluate", hook)
    item = grade(kind, {"answer_text": "Some answer."}, rubric_version_id=ObjectId())
    assert seen["text"] == "Some answer." and seen["item"]["writing_check"]["word_count"] == 2
    assert seen["final_try"] is False  # only the worker's last try softens a model failure
    assert item["method"] == "SEMANTIC_FEEDBACK" and item["mark"] is None
    assert item["item_status"] == "FEEDBACK_READY"
    assert item["index_status"] == "VALIDATION_PENDING" and item["rubric_version"]


def test_grade_attempt_calls_after_item_once_per_question() -> None:
    calls = []
    attempt = {"snapshots": [snap("MCQ"), snap("SHORT")], "responses": []}
    rules.grade_attempt(attempt, lambda: calls.append(1))
    assert len(calls) == 2


def test_semantic_without_a_usable_rubric_is_feedback_unavailable() -> None:
    item = grade("DESCRIPTIVE", {"answer_text": "x"}, rubric_state="MISSING", rubric=None)
    assert item["mark"] is None and item["item_status"] == "FEEDBACK_UNAVAILABLE"


def test_semantic_blank_is_not_answered_and_null() -> None:
    item = grade("DESCRIPTIVE", {"answer_text": "   "})
    assert item["mark"] is None and item["item_status"] == rules.NOT_ANSWERED


@pytest.mark.parametrize("kind", ["ESSAY", "PRECIS"])
def test_essay_and_precis_are_never_auto_graded(kind: str) -> None:
    item = grade(kind, {"answer_text": "one two three"})
    assert item["method"] == "HUMAN_REVIEW" and item["mark"] is None
    assert item["item_status"] == rules.NOT_AUTO_GRADED
    assert item["writing_check"]["kind"] == kind and item["writing_check"]["word_count"] == 3
    assert item["feedback"][0] == "3 words (limit 400)."


# ---- attempt summary (FR-016) ----


def test_total_only_when_every_mark_exists() -> None:
    marked = [{"mark": 1.0}, {"mark": 0.0}]
    assert rules.summarise(marked) == ("COMPLETED", 1.0)
    assert rules.summarise([*marked, {"mark": None}]) == ("COMPLETED_PARTIAL", None)


def test_grade_attempt_matches_responses_by_question_id() -> None:
    first, second = snap("MCQ"), snap("MCQ")
    attempt = {
        "snapshots": [first, second],
        "responses": [{"question_id": second["question_id"], "selected_option_id": "B"}],
    }
    marks = [item["mark"] for item in rules.grade_attempt(attempt)]
    assert marks == [0.0, 2.0]


# ---- SHORT with a declared numeric tolerance (A1.12, issue 44; Alg 5.7 step 03) ----


def tolerant(accepted: list[str], tolerance, answer: str) -> dict:
    key = {"accepted_answers": accepted, "tolerance": tolerance}
    return grade("SHORT", {"answer_text": answer}, key=key)


@pytest.mark.parametrize(
    ("accepted", "tolerance", "answer"),
    [
        (["3.1416"], 0.01, "3.14"),  # the issue's example
        (["3.1416"], 0.01, "3.1316"),  # the lower boundary is included
        (["3.1416"], 0.01, "3.1516"),  # and the upper one
        (["1947"], 1, "1948"),
        (["-0.5"], 0.1, "-0.45"),
        (["1,000"], 5, "1,004"),
        (["Quaid-e-Azam", "2.5"], 0.05, "2.46"),
    ],
)
def test_short_number_within_the_declared_tolerance_gets_full_marks(
    accepted: list[str], tolerance, answer: str
) -> None:
    item = tolerant(accepted, tolerance, answer)
    assert item["mark"] == 2.0 and item["item_status"] == rules.MARKED
    assert item["feedback"][0].startswith("Within the declared tolerance")


@pytest.mark.parametrize(
    ("accepted", "tolerance", "answer"),
    [
        (["3.1416"], 0.01, "3.1"),
        (["3.1416"], 0.01, "3.1517"),  # just outside
        (["1947"], 1, "1949"),
        (["0.5"], 0.1, "-0.5"),
    ],
)
def test_short_number_outside_the_declared_tolerance_is_zero(
    accepted: list[str], tolerance, answer: str
) -> None:
    item = tolerant(accepted, tolerance, answer)
    assert item["mark"] == 0.0 and item["item_status"] == rules.MARKED
    assert item["feedback"][0].startswith("Not within the declared tolerance")


@pytest.mark.parametrize("answer", ["about 3.14", "3.14 cm", "pi", "not 3.1416", "22/7"])
def test_tolerance_never_zeroes_an_answer_that_is_not_one_number(answer: str) -> None:
    item = tolerant(["3.1416"], 0.01, answer)
    assert item["mark"] is None and item["item_status"] == rules.NEEDS_REVIEW


def test_without_a_declared_tolerance_close_decimals_stay_exact() -> None:
    """The SRS allows tolerance only where the question declares one (today's behaviour)."""
    item = short(["3.1416"], "3.14")
    assert item["mark"] == 0.0 and item["feedback"] == ["Not an accepted value."]


@pytest.mark.parametrize("bad", [0, -0.01, "0.01", True, float("nan"), float("inf"), [0.1]])
def test_an_invalid_stored_tolerance_is_an_item_error_not_a_mark(bad) -> None:
    item = tolerant(["3.1416"], bad, "3.14")
    assert item["mark"] is None and item["item_status"] == rules.ERROR


def test_a_blank_answer_with_a_tolerance_is_still_zero() -> None:
    item = tolerant(["3.1416"], 0.01, "  ")
    assert item["mark"] == 0.0 and item["feedback"] == ["Not answered."]


# ---- declared mode (FR-047, BR-05, D51) ----


@pytest.mark.parametrize(
    ("kind", "mode", "method"),
    [
        ("MCQ", "OBJECTIVE", "KEY_MATCH"),
        ("SHORT", "OBJECTIVE", "RULE_CHECK"),
        ("ESSAY", "REVIEWER", "HUMAN_REVIEW"),
        ("PRECIS", "SEMANTIC", "HUMAN_REVIEW"),  # stored before D51: still a reviewer route
        ("ESSAY", None, "HUMAN_REVIEW"),
    ],
)
def test_route_follows_type_and_a_fitting_mode(kind: str, mode: str | None, method: str) -> None:
    item = grade(kind, {"answer_text": "x", "selected_option_id": "B"}, assessment_mode=mode)
    assert item["method"] == method and item["item_status"] != rules.ERROR


@pytest.mark.parametrize(
    ("kind", "mode"),
    [("MCQ", "SEMANTIC"), ("SHORT", "REVIEWER"), ("DESCRIPTIVE", "OBJECTIVE"), ("ESSAY", "X")],
)
def test_a_mode_that_does_not_fit_the_type_is_an_item_error(kind: str, mode: str) -> None:
    item = grade(kind, {"answer_text": "x", "selected_option_id": "B"}, assessment_mode=mode)
    assert item["item_status"] == rules.ERROR and item["mark"] is None


# ---- numeric short keys (Algorithm 5.7 step 03, D52) ----


@pytest.mark.parametrize(
    ("key", "numeric"),
    [
        ({"accepted_answers": ["3.1416"], "tolerance": 0.01}, True),
        ({"accepted_answers": ["3.1416", "-2", "1,947"], "tolerance": 0.5}, True),
        ({"accepted_answers": ["3.1416"]}, False),
        ({"accepted_answers": ["3.1416", "pi"], "tolerance": 0.01}, False),
        ({"accepted_answers": [], "tolerance": 0.01}, False),
        ({}, False),
        (None, False),
    ],
)
def test_numeric_key(key, numeric: bool) -> None:
    assert rules.numeric_key(key) is numeric


@pytest.mark.parametrize(("text", "ok"), [("3.14", True), ("-2", True), ("3 cm", False)])
def test_single_number(text: str, ok: bool) -> None:
    assert rules.single_number(text) is ok
