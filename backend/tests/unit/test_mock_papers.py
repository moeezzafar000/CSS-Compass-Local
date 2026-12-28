"""T5 mock papers: composing the FPSC layout, the paper rules on a save, grouping marks.

Pure functions only (no database). Synthetic questions.
"""

import random
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace

import pytest
from bson import ObjectId

from app.errors import AppError
from app.services import mock_papers

NOW = datetime(2026, 12, 7, 10, 0, tzinfo=UTC)
SCIENCE, ABILITY = ObjectId(), ObjectId()
CODES = {SCIENCE: "GSA-01", ABILITY: "GSA-04"}


def subject(code: str = "PA") -> dict:
    return {"_id": ObjectId(), "code": code, "name": "Pakistan Affairs"}


def q(kind: str = "MCQ", mark: float = 1, topic: ObjectId | None = None, version: int = 1):
    return {
        "_id": ObjectId(),
        "question_id": ObjectId(),
        "version": version,
        "type": kind,
        "topic_ids": [topic or ObjectId()],
        "max_mark": mark,
    }


def bank(mcqs: int, written: int, kind: str = "DESCRIPTIVE", mark: float = 20) -> list[dict]:
    return [q() for _ in range(mcqs)] + [q(kind, mark) for _ in range(written)]


def compose(code: str, pool: list[dict], codes: dict | None = None) -> dict:
    return mock_papers.compose(subject(code), pool, codes or {}, random.Random(1)).layout


def test_full_standard_paper_matches_the_real_layout() -> None:
    layout = compose("PA", bank(25, 9))
    part_one, part_two = layout["sections"]
    assert layout["full_size"] and layout["notes"] == []
    assert (part_one["key"], part_one["question_count"], part_one["compulsory"]) == (
        "PART_I",
        20,
        True,
    )
    assert part_one["minutes"] == 30 and part_one["max_mark"] == 20
    assert part_one["numbers"][0] == "1 (i)" and part_one["numbers"][-1] == "1 (xx)"
    assert (part_two["question_count"], part_two["attempt"]) == (7, 4)
    assert part_two["max_mark"] == 80 and part_two["opens_after"] == "PART_I"
    assert part_two["numbers"] == ["2", "3", "4", "5", "6", "7", "8"]
    assert "Attempt only 4 of these 7" in part_two["instructions"][0]
    assert layout["total_marks"] == 100 and layout["total_minutes"] == 180


def test_small_bank_scales_questions_attempts_and_time() -> None:
    layout = compose("CA", bank(5, 4))
    part_one, part_two = layout["sections"]
    assert not layout["full_size"]
    assert "not big enough for the full paper" in layout["notes"][0]
    assert part_one["question_count"] == 5 and part_one["minutes"] == 8  # 30 * 5/20, rounded up
    assert (part_two["question_count"], part_two["attempt"]) == (4, 3)  # 4/7 of 4, rounded up
    assert part_two["max_mark"] == 60
    assert layout["total_marks"] == 65
    assert layout["total_minutes"] == 8 + 113  # 150/80 minutes per mark for 60 marks


def test_part_two_puts_long_answers_first_and_counts_the_best_marks() -> None:
    pool = bank(0, 2) + [q("SHORT", 2) for _ in range(5)] + [q("ESSAY", 100)]
    (part_two,) = compose("PA", pool)["sections"]
    kinds = [
        next(p["type"] for p in pool if p["question_id"] == i) for i in part_two["question_ids"]
    ]
    assert kinds == ["DESCRIPTIVE"] * 2 + ["SHORT"] * 5  # an essay is not a Part II question
    assert part_two["attempt"] == 4 and part_two["max_mark"] == 20 + 20 + 2 + 2
    assert part_two["opens_after"] is None  # no Part I in this paper
    assert part_two["numbers"][0] == "1"


def test_gsa_splits_part_two_by_topic() -> None:
    pool = bank(3, 0) + [q("SHORT", 5, SCIENCE) for _ in range(4)] + [q("SHORT", 5, ABILITY)]
    layout = compose("GSA", pool, CODES)
    keys = [s["key"] for s in layout["sections"]]
    assert keys == ["PART_I", "SECTION_A", "SECTION_B"]
    section_a, section_b = layout["sections"][1:]
    assert (section_a["question_count"], section_a["attempt"]) == (4, 2)
    assert (section_b["question_count"], section_b["attempt"], section_b["compulsory"]) == (
        1,
        1,
        True,
    )
    assert section_a["numbers"] == ["2", "3", "4", "5"] and section_b["numbers"] == ["6"]


def test_essay_paper_is_one_essay_from_the_list() -> None:
    pool = [q("ESSAY", 100) for _ in range(3)] + bank(5, 2)
    layout = compose("ENG-ESSAY", pool)
    (essay,) = layout["sections"]
    assert (essay["question_count"], essay["attempt"]) == (3, 1)
    assert essay["max_mark"] == 100 and layout["total_minutes"] == 180
    assert not any(i.startswith("Part II") for i in layout["instructions"])


def test_precis_paper_is_all_compulsory() -> None:
    pool = [q("PRECIS", 20), q("SHORT", 5), q("SHORT", 5)] + bank(4, 0)
    objective, paper = compose("ENG-PC", pool)["sections"]
    assert objective["max_mark"] == 4 and objective["minutes"] == 6
    assert paper["opens_after"] == "PART_I"
    assert paper["compulsory"] and paper["attempt"] == 3 and paper["max_mark"] == 30
    assert "compulsory" in paper["instructions"][0]


def test_only_the_newest_published_version_is_used() -> None:
    old = q("DESCRIPTIVE", 20)
    new = {**q("DESCRIPTIVE", 20, version=2), "question_id": old["question_id"]}
    (part_two,) = compose("PA", [old, new])["sections"]
    assert part_two["question_ids"] == [old["question_id"]]
    composed = mock_papers.compose(subject(), [old, new], {}, random.Random(1))
    assert composed.questions == [new]


def test_unknown_subject_gets_the_standard_layout_and_empty_bank_is_refused() -> None:
    assert [s["key"] for s in compose("NEW", bank(2, 1))["sections"]] == ["PART_I", "PART_II"]
    with pytest.raises(AppError) as error:
        compose("PA", [])
    assert error.value.status == 422


# --- check_save ---------------------------------------------------------------------------


def attempt_with(layout: dict, answered: dict | None = None) -> dict:
    ids = [i for s in layout["sections"] for i in s["question_ids"]]
    responses = [
        {"question_id": i, "answer_text": (answered or {}).get(i), "selected_option_id": None}
        for i in ids
    ]
    return {"paper": layout, "responses": responses}


def started(pool: list[dict], code: str = "PA") -> dict:
    return mock_papers.start_clock(compose(code, pool), NOW)


TEXT = {"answer_text": "My answer", "selected_option_id": None}
BLANK = {"answer_text": None, "selected_option_id": None}


def test_part_two_waits_for_part_one() -> None:
    layout = started(bank(4, 4))
    part_one, part_two = layout["sections"]
    assert part_one["closes_at"] == NOW + timedelta(minutes=6)
    attempt = attempt_with(layout)
    with pytest.raises(AppError) as error:
        mock_papers.check_save(attempt, part_two["question_ids"][0], TEXT, NOW)
    assert error.value.code == "SECTION_NOT_OPEN"
    mock_papers.check_save(attempt, part_one["question_ids"][0], TEXT, NOW)
    mock_papers.check_save(attempt, part_two["question_ids"][0], TEXT, part_one["closes_at"])


def test_part_one_is_collected_when_its_time_ends() -> None:
    """Issue 42: no late-save grace. Part I takes saves only while closes_at > now."""
    layout = started(bank(4, 4))
    part_one = layout["sections"][0]
    first = part_one["question_ids"][0]
    attempt = attempt_with(layout)
    mock_papers.check_save(attempt, first, TEXT, part_one["closes_at"] - timedelta(milliseconds=1))
    for late in (timedelta(0), timedelta(seconds=1), timedelta(seconds=10)):
        with pytest.raises(AppError) as error:
            mock_papers.check_save(attempt, first, TEXT, part_one["closes_at"] + late)
        assert error.value.code == "SECTION_CLOSED"


def test_choice_limit_refuses_one_more_answer_but_allows_edits_and_clearing() -> None:
    layout = started(bank(0, 4))
    (part_two,) = layout["sections"]
    ids = part_two["question_ids"]
    attempt = attempt_with(layout, {ids[0]: "a", ids[1]: "b", ids[2]: "c"})
    with pytest.raises(AppError) as error:
        mock_papers.check_save(attempt, ids[3], TEXT, NOW)
    assert error.value.code == "CHOICE_LIMIT" and error.value.status == 409
    mock_papers.check_save(attempt, ids[0], TEXT, NOW)  # editing a chosen answer
    mock_papers.check_save(attempt, ids[3], BLANK, NOW)  # clearing is always allowed


def test_no_layout_means_no_paper_rules() -> None:
    mock_papers.check_save({"responses": []}, ObjectId(), TEXT, NOW)


# --- paper_results ------------------------------------------------------------------------


def item(question_id, mark, status="MARKED"):
    return SimpleNamespace(question_id=str(question_id), mark=mark, item_status=status)


def marked_attempt(pool: list[dict], answers: dict) -> dict:
    layout = started(pool)
    attempt = attempt_with(layout, answers)
    attempt.update(
        _id=ObjectId(),
        snapshots=[{"question_id": p["question_id"], "max_mark": p["max_mark"]} for p in pool],
    )
    return attempt


def test_results_total_only_when_every_counted_answer_is_marked() -> None:
    pool = bank(2, 0) + [q("SHORT", 5) for _ in range(4)]
    mcq1, mcq2, s1, s2, s3, s4 = (p["question_id"] for p in pool)
    attempt = marked_attempt(pool, {mcq1: "A", s1: "x", s2: "y"})
    items = [item(mcq1, 1.0), item(mcq2, 0.0), item(s1, 5.0), item(s2, 0.0)]
    items += [item(s3, 0.0), item(s4, 0.0)]
    marked = SimpleNamespace(status="COMPLETED", message="", items=items)
    result = mock_papers.paper_results(attempt, marked)
    part_one, part_two = result.sections
    assert part_one.mark == 1.0 and part_one.max_mark == 2
    assert part_two.attempt == 3 and part_two.answered == 2 and part_two.unanswered_required == 1
    assert part_two.mark == 5.0 and part_two.max_mark == 15
    assert sorted(r.counted for r in part_two.questions) == [False, False, True, True]
    assert result.total_mark == 6.0 and result.total_max == 17

    items[2] = item(s1, None, "NEEDS_REVIEW")
    result = mock_papers.paper_results(attempt, marked)
    assert result.sections[1].mark is None and result.sections[1].awaiting_mark == 1
    assert result.total_mark is None and result.sections[0].mark == 1.0
    assert "not zeros" in result.message


def test_results_before_marking_have_no_marks() -> None:
    pool = bank(2, 1)
    attempt = marked_attempt(pool, {})
    waiting = SimpleNamespace(status="SUBMITTED", message="", items=[])
    result = mock_papers.paper_results(attempt, waiting)
    assert result.total_mark is None and all(s.mark is None for s in result.sections)
    assert result.message.startswith("Your paper is submitted")


def test_a_handed_in_part_is_closed_at_once() -> None:
    layout = started(bank(4, 4))
    part_one = layout["sections"][0]
    part_one["closes_at"] = NOW
    part_one["handed_in"] = True
    attempt = attempt_with(layout)
    with pytest.raises(AppError) as error:
        mock_papers.check_save(
            attempt, part_one["question_ids"][0], TEXT, NOW + timedelta(seconds=1)
        )
    assert error.value.code == "SECTION_CLOSED"
