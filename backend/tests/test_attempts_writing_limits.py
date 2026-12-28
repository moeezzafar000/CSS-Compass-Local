"""A1.4 (FR-013, FR-023): word limits on written answers and blank submissions.

Descriptive and analytical answers stop at 600 words, essays at 3,000 and précis at 500, even
when a question stores no word_limit, and a stricter limit on the question wins. A practice
attempt with nothing answered is refused with 422; a mock paper may be handed in with skipped
questions, which are recorded as not answered. Synthetic text only.
"""

from datetime import timedelta

import pytest
from bson import ObjectId

from app.services import assessment_engine
from app.services.clock import utc_now
from tests.factories.learning import OTHER_SUBJECT, SUBJECT, make_subject
from tests.factories.practice import make_question

ATTEMPTS = "/api/v1/attempts"


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics", "worker_state"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)


def words(n: int, word: str = "word") -> str:
    return " ".join([word] * n)


def put(client, csrf, attempt_id, question_id, revision=0, **answer):
    url = f"{ATTEMPTS}/{attempt_id}/responses/{question_id}"
    return client.put(url, json={**answer, "expected_revision": revision}, headers=csrf)


def submit(client, csrf, attempt_id):
    return client.post(f"{ATTEMPTS}/{attempt_id}/submit", headers=csrf)


def stored(db, attempt_id) -> dict:
    return db.attempts.find_one({"_id": ObjectId(attempt_id)})


def error(response) -> tuple[int, str]:
    return response.status_code, response.json()["error"]["code"]


def issues(response) -> list[tuple[str, str]]:
    return [(f["path"], f["issue"]) for f in response.json()["error"]["fields"]]


def start(client, csrf, ids: list[str], mode: str = "QUESTION_BANK"):
    body = {"mode": mode, "subject_id": SUBJECT, "question_ids": ids}
    return client.post(ATTEMPTS, json=body, headers=csrf)


@pytest.fixture
def writing(client, signed_in, db) -> dict:
    """One open attempt with a written question of every type, none storing a word_limit,
    plus a descriptive with a stricter limit (100) and one stored above the pilot maximum."""
    ids = {
        "descriptive": make_question(db, 1, "DESCRIPTIVE", word_limit=None),
        "analytical": make_question(db, 2, "ANALYTICAL", word_limit=None),
        "essay": make_question(db, 3, "ESSAY", word_limit=None),
        "precis": make_question(db, 4, "PRECIS", word_limit=None),
        "strict": make_question(db, 5, "DESCRIPTIVE", word_limit=100),
        "too_high": make_question(db, 6, "DESCRIPTIVE", word_limit=900),
        "comprehension": make_question(db, 7, "COMPREHENSION", word_limit=None),
        "mcq": make_question(db, 8),
    }
    response = start(client, signed_in, list(ids.values()))
    assert response.status_code == 201, response.text
    return {"id": response.json()["id"], "body": response.json(), **ids}


# --- FR-013: the word limits ---------------------------------------------------------------


@pytest.mark.parametrize(
    ("which", "limit"),
    [("descriptive", 600), ("analytical", 600), ("essay", 3000), ("precis", 500)],
)
def test_default_limit_applies_when_the_question_has_none(
    client, signed_in, db, writing, which, limit
) -> None:
    stored_limit = next(
        s["word_limit"]
        for s in stored(db, writing["id"])["snapshots"]
        if str(s["question_id"]) == writing[which]
    )
    assert stored_limit is None  # nothing was written into the snapshot
    for revision, n in enumerate((limit - 1, limit)):
        saved = put(
            client, signed_in, writing["id"], writing[which], revision, answer_text=words(n)
        )
        assert saved.is_success
    over = put(client, signed_in, writing["id"], writing[which], 2, answer_text=words(limit + 1))
    assert error(over) == (422, "LIMIT_EXCEEDED")
    assert issues(over) == [("answer_text", "word_limit_exceeded")]
    assert f"{limit}-word limit" in over.json()["error"]["message"]


def test_the_refused_text_never_replaces_the_saved_answer(client, signed_in, db, writing) -> None:
    ok = put(client, signed_in, writing["id"], writing["descriptive"], answer_text=words(600))
    revision = ok.json()["revision"]
    over = put(
        client, signed_in, writing["id"], writing["descriptive"], revision, answer_text=words(601)
    )
    assert error(over) == (422, "LIMIT_EXCEEDED")
    document = stored(db, writing["id"])
    assert document["revision"] == revision
    detail = client.get(f"{ATTEMPTS}/{writing['id']}").json()
    [saved] = detail["responses"]
    assert saved["answer_text"] == words(600)
    # Reopening and saving again with the same revision still works.
    again = put(
        client, signed_in, writing["id"], writing["descriptive"], revision, answer_text=words(10)
    )
    assert again.is_success


def test_a_stricter_question_limit_wins(client, signed_in, writing) -> None:
    assert put(
        client, signed_in, writing["id"], writing["strict"], answer_text=words(100)
    ).is_success
    over = put(client, signed_in, writing["id"], writing["strict"], 1, answer_text=words(101))
    assert error(over) == (422, "LIMIT_EXCEEDED")
    assert "100-word limit" in over.json()["error"]["message"]


def test_a_stored_limit_above_the_pilot_maximum_never_raises_it(client, signed_in, writing) -> None:
    high = writing["too_high"]
    assert put(client, signed_in, writing["id"], high, answer_text=words(600)).is_success
    assert error(put(client, signed_in, writing["id"], high, 1, answer_text=words(601))) == (
        422,
        "LIMIT_EXCEEDED",
    )


def test_a_type_without_a_pilot_maximum_has_no_default_limit(client, signed_in, writing) -> None:
    comp = writing["comprehension"]
    assert put(client, signed_in, writing["id"], comp, answer_text=words(1500)).is_success


@pytest.mark.parametrize(
    "separator",
    [" ", "  ", "\n", "\r\n", "\t", "\u00a0", "\u3000", "\u2003", " \n\n "],
    ids=["space", "two spaces", "lf", "crlf", "tab", "nbsp", "ideographic", "em space", "mixed"],
)
def test_every_kind_of_whitespace_separates_words(client, signed_in, writing, separator) -> None:
    ok = separator.join(["word"] * 600)
    assert put(client, signed_in, writing["id"], writing["analytical"], answer_text=ok).is_success
    over = separator.join(["word"] * 601)
    response = put(client, signed_in, writing["id"], writing["analytical"], 1, answer_text=over)
    assert error(response) == (422, "LIMIT_EXCEEDED")


def test_punctuation_and_trailing_breaks_do_not_change_the_count(
    client, signed_in, writing
) -> None:
    sentence = 'Word, word; word. (word) "word" word!\n\n'
    text = sentence * 100  # 600 words
    assert put(
        client, signed_in, writing["id"], writing["descriptive"], answer_text=text
    ).is_success
    over = text + "one more"
    response = put(client, signed_in, writing["id"], writing["descriptive"], 1, answer_text=over)
    assert error(response) == (422, "LIMIT_EXCEEDED")


def test_zero_width_spaces_do_not_hide_words(client, signed_in, writing) -> None:
    """U+200B is not whitespace for the browser or the server, so 601 glued tokens are one."""
    glued = "\u200b".join(["word"] * 5000)
    assert put(client, signed_in, writing["id"], writing["precis"], answer_text=glued).is_success


def test_mcq_and_other_answers_are_still_validated_against_the_snapshot(
    client, signed_in, writing
) -> None:
    bad = put(client, signed_in, writing["id"], writing["mcq"], answer_text="A")
    assert (bad.status_code, issues(bad)) == (422, [("answer_text", "wrong_answer_kind")])
    assert put(client, signed_in, writing["id"], writing["mcq"], selected_option_id="B").is_success


def test_a_text_of_very_long_words_is_stopped_by_the_character_cap(
    client, signed_in, writing
) -> None:
    """Under 3,000 words but over 30,000 characters: refused as too long, never truncated."""
    text = words(2900, "supercalifragilistic")
    response = put(client, signed_in, writing["id"], writing["essay"], answer_text=text)
    assert error(response) == (422, "VALIDATION_FAILED")
    assert issues(response) == [("answer_text", "string_too_long")]


def test_the_start_response_shows_the_limit_that_will_be_enforced(writing) -> None:
    by_id = {q["question_id"]: q for q in writing["body"]["questions"]}
    shown = {
        name: by_id[writing[name]]["word_limit"]
        for name in writing
        if name
        in {
            "descriptive",
            "analytical",
            "essay",
            "precis",
            "strict",
            "too_high",
            "comprehension",
            "mcq",
        }
    }
    assert shown == {
        "descriptive": 600,
        "analytical": 600,
        "essay": 3000,
        "precis": 500,
        "strict": 100,
        "too_high": 600,
        "comprehension": None,
        "mcq": None,
    }


def test_reopening_shows_the_same_limits_and_the_marking_mode(client, signed_in, writing) -> None:
    detail = client.get(f"{ATTEMPTS}/{writing['id']}").json()
    by_id = {q["question_id"]: q for q in detail["questions"]}
    assert by_id[writing["essay"]]["word_limit"] == 3000
    modes = {
        name: by_id[writing[name]]["marking_mode"]
        for name in ("mcq", "descriptive", "essay", "precis")
    }
    assert modes == {
        "mcq": "AUTOMATIC",
        "descriptive": "FEEDBACK_ONLY",
        "essay": "REVIEWER",
        "precis": "REVIEWER",
    }


def test_the_snapshot_is_not_changed_by_a_later_edit_or_by_the_limits(
    client, signed_in, db, writing
) -> None:
    before = stored(db, writing["id"])["snapshots"]
    db.question_versions.update_many({}, {"$set": {"word_limit": 5, "prompt": "Edited later"}})
    put(client, signed_in, writing["id"], writing["descriptive"], answer_text=words(600))
    after = stored(db, writing["id"])["snapshots"]
    assert after == before
    # The attempt still enforces its frozen question, not the edited one.
    assert put(
        client, signed_in, writing["id"], writing["descriptive"], 1, answer_text=words(500)
    ).is_success


def test_only_the_owner_can_save_or_submit(client, signed_in, register, login, writing) -> None:
    register(email="student2@example.test")
    csrf = {"X-CSRF-Token": login(email="student2@example.test").json()["csrf_token"]}
    saved = put(client, csrf, writing["id"], writing["descriptive"], answer_text=words(5))
    assert saved.status_code == 404
    over = put(client, csrf, writing["id"], writing["descriptive"], answer_text=words(5000))
    assert over.status_code == 404  # not a limit error: nothing about the attempt is revealed
    assert submit(client, csrf, writing["id"]).status_code == 404


# --- FR-023: blank practice submissions ----------------------------------------------------


def test_a_practice_attempt_with_nothing_answered_is_refused(
    client, signed_in, db, writing
) -> None:
    response = submit(client, signed_in, writing["id"])
    assert error(response) == (422, "VALIDATION_FAILED")
    assert issues(response) == [("answers", "blank_submission")]
    document = stored(db, writing["id"])
    assert document["status"] == "IN_PROGRESS" and document["active"] is True
    assert document["revision"] == 0 and document["submitted_at"] is None


@pytest.mark.parametrize("blank", ["", " ", "   \n\t  ", "\u00a0\u3000\n", "\ufeff"])
def test_blank_and_whitespace_only_text_is_no_answer(client, signed_in, db, writing, blank) -> None:
    assert put(client, signed_in, writing["id"], writing["essay"], answer_text=blank).is_success
    response = submit(client, signed_in, writing["id"])
    assert error(response) == (422, "VALIDATION_FAILED")
    assert issues(response) == [("answers", "blank_submission")]
    assert stored(db, writing["id"])["status"] == "IN_PROGRESS"


def test_an_answer_cleared_again_is_blank_again(client, signed_in, writing) -> None:
    first = put(client, signed_in, writing["id"], writing["mcq"], selected_option_id="A")
    put(
        client,
        signed_in,
        writing["id"],
        writing["mcq"],
        first.json()["revision"],
        selected_option_id=None,
    )
    assert issues(submit(client, signed_in, writing["id"])) == [("answers", "blank_submission")]


def test_a_refused_submit_can_be_retried_after_answering(client, signed_in, db, writing) -> None:
    assert submit(client, signed_in, writing["id"]).status_code == 422
    assert put(
        client, signed_in, writing["id"], writing["descriptive"], answer_text="Real words."
    ).is_success
    done = submit(client, signed_in, writing["id"])
    assert done.status_code == 202 and done.json()["status"] == "SUBMITTED"
    assert stored(db, writing["id"])["submission_reason"] == "MANUAL"
    # A repeat still returns the frozen attempt rather than an error.
    assert submit(client, signed_in, writing["id"]).json() == done.json()


def test_one_answered_question_is_enough(client, signed_in, writing) -> None:
    put(client, signed_in, writing["id"], writing["mcq"], selected_option_id="A")
    assert submit(client, signed_in, writing["id"]).status_code == 202


def test_the_deadline_still_closes_an_attempt_with_no_answers(
    client, signed_in, db, writing
) -> None:
    """The server's clock closing an attempt is not a refused submission: nothing was sent."""
    db.attempts.update_one(
        {"_id": ObjectId(writing["id"])}, {"$set": {"deadline": utc_now() - timedelta(minutes=5)}}
    )
    response = submit(client, signed_in, writing["id"])
    assert response.status_code == 202
    assert response.json()["submission_reason"] == "DEADLINE"


def test_topic_practice_is_refused_the_same_way(client, signed_in, db) -> None:
    from tests.factories.learning import T1

    make_question(db, 1, "DESCRIPTIVE", word_limit=None)
    body = {"mode": "TOPIC", "subject_id": SUBJECT, "topic_ids": [T1], "question_count": 1}
    attempt_id = client.post(ATTEMPTS, json=body, headers=signed_in).json()["id"]
    response = submit(client, signed_in, attempt_id)
    assert issues(response) == [("answers", "blank_submission")]


# --- mock paper: skipped questions are not a blank submission ------------------------------


def start_paper(client, csrf):
    body = {"mode": "MOCK_PAPER", "subject_id": SUBJECT, "timed": True}
    return client.post(ATTEMPTS, json=body, headers=csrf)


@pytest.fixture
def paper_bank(db) -> dict[str, list[str]]:
    return {
        "mcq": [make_question(db, n) for n in (1, 2, 3)],
        "short": [make_question(db, n, "SHORT") for n in (4, 5, 6, 7)],
    }


def test_a_mock_paper_can_be_handed_in_with_skipped_questions(
    client, signed_in, db, paper_bank
) -> None:
    paper = start_paper(client, signed_in).json()
    first = paper_bank["mcq"][0]
    assert put(client, signed_in, paper["id"], first, selected_option_id="A").is_success
    done = submit(client, signed_in, paper["id"])
    assert done.status_code == 202
    assessment_engine.run_cycle()
    results = client.get(f"{ATTEMPTS}/{paper['id']}/results").json()
    by_id = {i["question_id"]: i for i in results["items"]}
    assert by_id[first]["mark"] == 1.0
    skipped_mcq = by_id[paper_bank["mcq"][1]]
    skipped_short = by_id[paper_bank["short"][0]]
    # Algorithm 5.7 step 01: a skipped key-based question is a real zero, a skipped written
    # one has no mark; both say it was not answered rather than wrong.
    assert (skipped_mcq["mark"], skipped_mcq["selected_option_id"]) == (0.0, None)
    assert skipped_short["answer_text"] is None


def test_a_mock_paper_with_every_question_skipped_is_recorded_not_refused(
    client, signed_in, db, paper_bank
) -> None:
    paper = start_paper(client, signed_in).json()
    done = submit(client, signed_in, paper["id"])
    assert done.status_code == 202 and done.json()["submission_reason"] == "MANUAL"
    document = stored(db, paper["id"])
    assert all(r["saved_at"] is None for r in document["responses"])
    assessment_engine.run_cycle()
    body = client.get(f"{ATTEMPTS}/{paper['id']}/paper-results").json()
    assert [s["answered"] for s in body["sections"]] == [0, 0]
    part_one, part_two = body["sections"]
    # Skipped compulsory questions are counted against the paper; skipped optional ones are not.
    assert part_one["unanswered_required"] == 3
    assert not any(q["answered"] for s in body["sections"] for q in s["questions"])
    assert not any(q["counted"] for q in part_two["questions"])
    # Algorithm 5.7 step 01: a skipped key-based question is a real zero, not an error.
    assert (body["status"], body["total_mark"]) == ("COMPLETED", 0.0)
    assert {q["item_status"] for q in part_two["questions"]} == {"MARKED"}


def test_whitespace_in_a_mock_paper_is_a_skip_and_a_draft_can_still_be_cleared(
    client, signed_in, db, paper_bank
) -> None:
    paper = start_paper(client, signed_in).json()
    mcq = paper_bank["mcq"][0]
    first = put(client, signed_in, paper["id"], mcq, selected_option_id="A")
    cleared = put(
        client, signed_in, paper["id"], mcq, first.json()["revision"], selected_option_id=None
    )
    assert cleared.is_success
    detail = client.get(f"{ATTEMPTS}/{paper['id']}").json()
    assert [(r["selected_option_id"], r["answer_text"]) for r in detail["responses"]] == [
        (None, None)
    ]
    assert submit(client, signed_in, paper["id"]).status_code == 202
