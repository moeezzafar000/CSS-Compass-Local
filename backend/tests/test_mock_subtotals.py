"""A1.18: the wording and arithmetic of the provisional mock subtotal. Pure functions."""

from app.schemas.mock_papers import PaperQuestionResult
from app.services import mock_subtotals


def row(kind: str, mark: float | None, max_mark: float, counted: bool = True):
    return PaperQuestionResult(
        question_id="q",
        number="1",
        answered=counted,
        counted=counted,
        mark=mark,
        max_mark=max_mark,
        item_status=None,
        type=kind,
    )


def section(attempt: int, max_mark: float) -> dict:
    return {"attempt": attempt, "max_mark": max_mark}


def test_objective_marks_and_unmarked_writing() -> None:
    rows = [row("MCQ", 8, 10), row("DESCRIPTIVE", None, 20)]
    tally = mock_subtotals.tally_section(section(2, 30), rows, {"MCQ", "DESCRIPTIVE"})
    assert mock_subtotals.summary(tally) == "8/10 objective marks · writing unmarked"
    assert (tally.marked_mark, tally.marked_max, tally.unmarked, tally.unmarked_max) == (
        8,
        10,
        1,
        20,
    )


def test_no_marks_at_all_is_not_a_zero_subtotal() -> None:
    tally = mock_subtotals.tally_section(section(1, 20), [row("ESSAY", None, 20)], {"ESSAY"})
    assert mock_subtotals.summary(tally) == "No marks yet · writing unmarked"
    assert tally.marked_max == 0


def test_every_answer_marked_says_so() -> None:
    tally = mock_subtotals.tally_section(section(1, 5), [row("SHORT", 5, 5)], {"SHORT"})
    assert (
        mock_subtotals.summary(tally) == "5/5 objective marks · every answer that counts has a mark"
    )
    assert tally.unmarked == 0


def test_short_answer_awaiting_review_has_its_own_phrase() -> None:
    rows = [row("MCQ", 1, 1), row("SHORT", None, 5)]
    tally = mock_subtotals.tally_section(section(2, 6), rows, {"MCQ", "SHORT"})
    assert mock_subtotals.summary(tally) == "1/1 objective marks · short answers awaiting review"


def test_unchosen_objective_question_is_a_real_zero_in_the_denominator() -> None:
    rows = [row("SHORT", 5, 5)]  # 1 of the 2 required short answers was chosen
    tally = mock_subtotals.tally_section(section(2, 10), rows, {"SHORT"})
    assert (tally.marked_mark, tally.marked_max, tally.unmarked) == (5, 10, 0)


def test_unchosen_writing_question_is_unmarked_not_zero() -> None:
    rows = [row("DESCRIPTIVE", None, 20)]
    tally = mock_subtotals.tally_section(section(2, 40), rows, {"DESCRIPTIVE"})
    assert (tally.marked_max, tally.unmarked, tally.unmarked_max) == (0, 2, 40)


def test_optional_unanswered_questions_are_left_out() -> None:
    rows = [row("MCQ", 1, 1), row("DESCRIPTIVE", None, 20, counted=False)]
    tally = mock_subtotals.tally_section(section(1, 1), rows, {"MCQ", "DESCRIPTIVE"})
    assert (tally.marked_max, tally.unmarked) == (1, 0)


def test_marks_that_are_not_objective_say_marks_so_far() -> None:
    tally = mock_subtotals.Tally(marked_mark=12, marked_max=20, marked_types={"ESSAY"})
    assert mock_subtotals.summary(tally).startswith("12/20 marks so far")
