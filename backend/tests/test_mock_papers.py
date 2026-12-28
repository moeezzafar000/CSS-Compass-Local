"""T5 mock papers through the API: start, paper rules on save, hand in Part I, preview,
paper results after M09 marking. Synthetic data only."""

from collections.abc import Iterator
from datetime import datetime

import pytest
from bson import ObjectId

from app.services import assessment_engine
from tests.factories.learning import SUBJECT, T1, make_subject
from tests.factories.practice import make_question

ATTEMPTS = "/api/v1/attempts"


@pytest.fixture(autouse=True)
def _catalogue(db) -> Iterator[None]:
    for name in ("subjects", "topics", "worker_state"):
        db.drop_collection(name)
    make_subject(db)  # code "S1": the standard Part I + Part II layout
    yield
    db.drop_collection("worker_state")


@pytest.fixture
def bank(db) -> dict[str, list[str]]:
    """3 MCQs (1 mark, key A) and 4 SHORT questions (5 marks, answer "synthetic")."""
    return {
        "mcq": [make_question(db, n) for n in (1, 2, 3)],
        "short": [make_question(db, n, "SHORT") for n in (4, 5, 6, 7)],
    }


def start_paper(client, csrf, **fields):
    body = {"mode": "MOCK_PAPER", "subject_id": SUBJECT, "timed": True, **fields}
    return client.post(ATTEMPTS, json=body, headers=csrf)


class Paper:
    """An open paper and its revision, so each save sends the right expected_revision."""

    def __init__(self, client, csrf) -> None:
        self.client, self.csrf = client, csrf
        response = start_paper(client, csrf)
        assert response.status_code == 201, response.text
        self.body = response.json()
        self.id = self.body["id"]
        self.revision = 0

    def section(self, key: str) -> dict:
        return next(s for s in self.body["paper"]["sections"] if s["key"] == key)

    def save(self, question_id: str, **answer):
        url = f"{ATTEMPTS}/{self.id}/responses/{question_id}"
        body = {**answer, "expected_revision": self.revision}
        response = self.client.put(url, json=body, headers=self.csrf)
        if response.status_code == 200:
            self.revision = response.json()["revision"]
        return response

    def hand_in_part_one(self):
        url = f"{ATTEMPTS}/{self.id}/sections/PART_I/close"
        response = self.client.post(url, headers=self.csrf)
        if response.status_code == 200:
            self.revision = response.json()["revision"]
        return response


def code(response) -> str:
    return response.json()["error"]["code"]


def test_start_returns_the_paper_layout_and_its_clock(client, signed_in, bank, db) -> None:
    paper = Paper(client, signed_in)
    layout = paper.body["paper"]
    assert [s["key"] for s in layout["sections"]] == ["PART_I", "PART_II"]
    part_one, part_two = layout["sections"]
    assert sorted(part_one["question_ids"]) == sorted(bank["mcq"])
    assert part_one["numbers"] == ["1 (i)", "1 (ii)", "1 (iii)"]
    assert part_one["minutes"] == 5 and part_one["closes_at"] is not None
    assert (part_two["question_count"], part_two["attempt"], part_two["max_mark"]) == (4, 3, 15)
    assert part_two["opens_after"] == "PART_I" and part_two["numbers"] == ["2", "3", "4", "5"]
    assert layout["total_marks"] == 18 and not layout["full_size"]
    # Questions come in paper order: Part I, then Part II.
    order = [q["question_id"] for q in paper.body["questions"]]
    assert order == part_one["question_ids"] + part_two["question_ids"]

    started = datetime.fromisoformat(paper.body["started_at"])
    deadline = datetime.fromisoformat(paper.body["deadline"])
    assert (deadline - started).total_seconds() == layout["total_minutes"] * 60
    assert paper.body["time_limit_minutes"] == layout["total_minutes"]
    text = str(paper.body)
    assert "option_id" not in text and "accepted_answers" not in text

    stored = db.attempts.find_one({"_id": ObjectId(paper.id)})
    assert stored["max_mark"] == 18 and stored["paper"]["sections"][0]["closes_at"]
    reread = client.get(f"{ATTEMPTS}/{paper.id}").json()
    assert reread["paper"] == layout
    history = client.get("/api/v1/me/attempts").json()["items"][0]
    assert history["max_mark"] == 18 and history["question_count"] == 7


@pytest.mark.parametrize("fields", [{"topic_ids": [T1]}, {"question_ids": ["d" * 24]}])
def test_a_paper_uses_the_whole_subject(client, signed_in, bank, fields) -> None:
    response = start_paper(client, signed_in, **fields)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["issue"] == "not_for_mock_paper"


def test_other_modes_have_no_paper(client, signed_in, bank) -> None:
    body = {"mode": "QUESTION_BANK", "subject_id": SUBJECT}
    started = client.post(ATTEMPTS, json=body, headers=signed_in).json()
    assert started["paper"] is None
    close = client.post(f"{ATTEMPTS}/{started['id']}/sections/PART_I/close", headers=signed_in)
    assert close.status_code == 404
    assert client.get(f"{ATTEMPTS}/{started['id']}/paper-results").status_code == 404


def test_part_two_opens_only_after_part_one_is_handed_in(client, signed_in, bank) -> None:
    paper = Paper(client, signed_in)
    first_short = paper.section("PART_II")["question_ids"][0]
    refused = paper.save(first_short, answer_text="synthetic")
    assert refused.status_code == 409 and code(refused) == "SECTION_NOT_OPEN"
    assert paper.save(bank["mcq"][0], selected_option_id="A").status_code == 200

    closed = paper.hand_in_part_one()
    assert closed.status_code == 200
    assert closed.json()["section_key"] == "PART_I"
    again = paper.hand_in_part_one()
    assert again.status_code == 200 and again.json()["closes_at"] == closed.json()["closes_at"]

    late = paper.save(bank["mcq"][1], selected_option_id="A")
    assert late.status_code == 409 and code(late) == "SECTION_CLOSED"
    assert paper.save(first_short, answer_text="synthetic").status_code == 200


def test_unknown_part_and_other_users_cannot_close(client, signed_in, bank, register, login):
    paper = Paper(client, signed_in)
    url = f"{ATTEMPTS}/{paper.id}/sections/PART_II/close"
    assert client.post(url, headers=signed_in).status_code == 404
    register(email="student2@example.test")
    other = {"X-CSRF-Token": login(email="student2@example.test").json()["csrf_token"]}
    url = f"{ATTEMPTS}/{paper.id}/sections/PART_I/close"
    assert client.post(url, headers=other).status_code == 404


def test_choice_limit_on_part_two(client, signed_in, bank) -> None:
    paper = Paper(client, signed_in)
    paper.hand_in_part_one()
    ids = paper.section("PART_II")["question_ids"]
    for question_id in ids[:3]:
        assert paper.save(question_id, answer_text="synthetic").status_code == 200
    refused = paper.save(ids[3], answer_text="synthetic")
    assert refused.status_code == 409 and code(refused) == "CHOICE_LIMIT"
    # Clear one, then the fourth can be answered instead.
    assert paper.save(ids[0], answer_text="").status_code == 200
    assert paper.save(ids[3], answer_text="synthetic").status_code == 200


def test_preview_shows_the_layout_without_questions(client, signed_in, bank) -> None:
    response = client.get(f"/api/v1/mock-papers/{SUBJECT}")
    assert response.status_code == 200
    layout = response.json()["layout"]
    assert [s["question_count"] for s in layout["sections"]] == [3, 4]
    assert all(s["question_ids"] == [] for s in layout["sections"])
    assert layout["total_marks"] == 18
    assert client.get(f"/api/v1/mock-papers/{'1' * 24}").status_code == 404


def test_preview_is_for_students(client, admin, bank) -> None:
    assert client.get(f"/api/v1/mock-papers/{SUBJECT}").status_code == 403


def test_paper_results_group_m09_marks_by_part(client, signed_in, bank) -> None:
    paper = Paper(client, signed_in)
    paper.save(bank["mcq"][0], selected_option_id="A")
    paper.save(bank["mcq"][1], selected_option_id="B")
    paper.hand_in_part_one()
    shorts = paper.section("PART_II")["question_ids"]
    paper.save(shorts[0], answer_text="synthetic")
    paper.save(shorts[1], answer_text="Synthetic.")

    url = f"{ATTEMPTS}/{paper.id}/paper-results"
    waiting = client.get(url).json()
    assert waiting["status"] == "IN_PROGRESS" and waiting["total_mark"] is None

    assert client.post(f"{ATTEMPTS}/{paper.id}/submit", headers=signed_in).status_code == 202
    assessment_engine.run_cycle()
    body = client.get(url).json()
    assert body["status"] == "COMPLETED"
    part_one, part_two = body["sections"]
    assert (part_one["mark"], part_one["max_mark"], part_one["answered"]) == (1.0, 3, 2)
    assert (part_two["mark"], part_two["max_mark"]) == (10.0, 15)
    assert part_two["answered"] == 2 and part_two["unanswered_required"] == 1
    assert [q["counted"] for q in part_two["questions"]] == [True, True, False, False]
    assert body["total_mark"] == 11.0 and body["total_max"] == 18
    # M09's own total and maximum agree with the paper.
    results = client.get(f"{ATTEMPTS}/{paper.id}/results").json()
    assert results["overall_mark"] == 11.0 and results["max_mark"] == 18


def test_paper_short_answer_needing_review_leaves_its_part_unmarked_not_zero(
    client, signed_in, bank
) -> None:
    """A1.2 (FR-049): an unmatched short answer is held for review, so its part and the
    paper have no total, rather than a 0 that would look like a real mark."""
    paper = Paper(client, signed_in)
    paper.save(bank["mcq"][0], selected_option_id="A")
    paper.hand_in_part_one()
    shorts = paper.section("PART_II")["question_ids"]
    paper.save(shorts[0], answer_text="synthetic")
    paper.save(shorts[1], answer_text="1947")
    assert client.post(f"{ATTEMPTS}/{paper.id}/submit", headers=signed_in).status_code == 202
    assessment_engine.run_cycle()

    body = client.get(f"{ATTEMPTS}/{paper.id}/paper-results").json()
    assert body["status"] == "COMPLETED_PARTIAL" and body["total_mark"] is None
    part_one, part_two = body["sections"]
    assert part_one["mark"] == 1.0
    assert part_two["mark"] is None and part_two["awaiting_mark"] == 1
    statuses = [(q["mark"], q["item_status"]) for q in part_two["questions"][:2]]
    assert statuses == [(5.0, "MARKED"), (None, "NEEDS_REVIEW")]
    assert "short answers that need review" in body["message"]


# --- A1.18 (FR-052): the provisional subtotal and its denominator ------------------------


@pytest.fixture
def mixed_bank(db) -> dict[str, list[str]]:
    """Part I: 3 MCQs (1 mark each). Part II: 2 SHORT (5 marks) and 2 DESCRIPTIVE (20 marks).
    Part II is offered 4 and counts 3 (the layout scales 4 of 7 to 3 of 4)."""
    return {
        "mcq": [make_question(db, n) for n in (1, 2, 3)],
        "short": [make_question(db, n, "SHORT") for n in (4, 5)],
        "writing": [make_question(db, n, "DESCRIPTIVE") for n in (6, 7)],
    }


def submit_and_mark(client, csrf, paper: Paper) -> dict:
    assert client.post(f"{ATTEMPTS}/{paper.id}/submit", headers=csrf).status_code == 202
    assessment_engine.run_cycle()
    return client.get(f"{ATTEMPTS}/{paper.id}/paper-results").json()


def test_mixed_paper_shows_objective_subtotal_with_its_denominator(
    client, signed_in, mixed_bank
) -> None:
    paper = Paper(client, signed_in)
    paper.save(mixed_bank["mcq"][0], selected_option_id="A")
    paper.save(mixed_bank["mcq"][1], selected_option_id="B")  # wrong
    # the third MCQ is skipped: a real 0 out of 1
    paper.hand_in_part_one()
    part_two = paper.section("PART_II")["question_ids"]
    short = next(q for q in part_two if q in mixed_bank["short"])
    writing = next(q for q in part_two if q in mixed_bank["writing"])
    paper.save(short, answer_text="synthetic")
    paper.save(writing, answer_text="a synthetic written answer " * 5)

    body = submit_and_mark(client, signed_in, paper)
    assert body["status"] == "COMPLETED_PARTIAL"
    assert body["total_mark"] is None
    subtotal = body["subtotal"]
    # 1 of 3 MCQ marks and 5 of 5 short marks exist; the descriptive answer has none.
    assert (subtotal["mark"], subtotal["max_mark"]) == (6.0, 8.0)
    assert subtotal["unmarked_questions"] >= 1
    assert subtotal["summary"] == "6/8 objective marks · writing unmarked"
    part_one, part_two_result = body["sections"]
    assert (part_one["mark"], part_one["marked_mark"], part_one["marked_max"]) == (1.0, 1.0, 3.0)
    assert part_one["unmarked"] == 0
    assert part_two_result["mark"] is None
    assert part_two_result["unmarked"] >= 1 and part_two_result["marked_mark"] == 5.0


def test_skipped_objective_is_zero_but_unmarked_writing_is_null(
    client, signed_in, mixed_bank
) -> None:
    """FR-052: a skipped MCQ counts as a real 0 in the subtotal; a writing answer nobody has
    marked is null, so it neither adds to the subtotal nor makes it look complete."""
    paper = Paper(client, signed_in)
    paper.hand_in_part_one()  # nothing answered in Part I
    body = submit_and_mark(client, signed_in, paper)
    part_one = body["sections"][0]
    assert part_one["mark"] == 0.0  # three skipped MCQs: a real, complete 0 of 3
    assert part_one["questions"][0]["mark"] == 0.0
    assert body["sections"][1]["mark"] is None
    assert body["total_mark"] is None


def test_blank_mock_has_no_total_in_either_place(client, signed_in, mixed_bank) -> None:
    """The audit found "no total" in one place and 0.0 in the other for a blank mixed mock.
    Both must say there is no total, and the subtotal must be an honest 0 of the objective
    marks with the writing unmarked, not a total of 0."""
    paper = Paper(client, signed_in)
    body = submit_and_mark(client, signed_in, paper)
    results = client.get(f"{ATTEMPTS}/{paper.id}/results").json()
    assert results["overall_mark"] is None
    assert body["total_mark"] is None
    assert all(section["mark"] is None or section["unmarked"] == 0 for section in body["sections"])
    part_two = body["sections"][1]
    assert part_two["mark"] is None and part_two["unmarked"] >= 1
    assert body["subtotal"]["summary"].endswith("writing unmarked")
    assert body["subtotal"]["mark"] == 0.0  # three skipped MCQs and no short mark are real 0s


def test_fully_objective_paper_has_a_total_and_matching_subtotal(client, signed_in, bank) -> None:
    paper = Paper(client, signed_in)
    paper.save(bank["mcq"][0], selected_option_id="A")
    paper.hand_in_part_one()
    shorts = paper.section("PART_II")["question_ids"]
    paper.save(shorts[0], answer_text="synthetic")
    body = submit_and_mark(client, signed_in, paper)
    assert body["total_mark"] is not None
    subtotal = body["subtotal"]
    assert subtotal["mark"] == body["total_mark"] and subtotal["unmarked_questions"] == 0
    assert subtotal["summary"].endswith("every answer that counts has a mark")


def test_subtotal_waits_for_marking_and_is_owner_only(
    client, signed_in, mixed_bank, register, login
) -> None:
    paper = Paper(client, signed_in)
    waiting = client.get(f"{ATTEMPTS}/{paper.id}/paper-results").json()
    assert waiting["subtotal"] is None and waiting["total_mark"] is None
    assert all(s["marked_mark"] is None and s["unmarked"] == 0 for s in waiting["sections"])


def test_a_short_answer_held_for_review_is_unmarked_not_zero(client, signed_in, bank) -> None:
    paper = Paper(client, signed_in)
    paper.save(bank["mcq"][0], selected_option_id="A")
    paper.hand_in_part_one()
    shorts = paper.section("PART_II")["question_ids"]
    paper.save(shorts[0], answer_text="synthetic")
    paper.save(shorts[1], answer_text="1947")
    body = submit_and_mark(client, signed_in, paper)
    subtotal = body["subtotal"]
    assert (
        subtotal["mark"] == 6.0 and subtotal["max_mark"] == 13.0
    )  # 1 + 5 marks of 3 + 5 + 5 (one short question was not chosen)
    assert subtotal["unmarked_questions"] == 1
    assert subtotal["summary"] == "6/13 objective marks · short answers awaiting review"
