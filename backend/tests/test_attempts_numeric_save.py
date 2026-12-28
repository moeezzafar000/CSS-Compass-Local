"""FR-049, Algorithm 5.7 step 03 (D52): a numeric short answer's syntax is checked on save.

Only a SHORT key that declares a tolerance and lists plain numbers is numeric. Its answer must
be one number; anything else is refused with 422 and nothing is stored. Other short questions
still take any text (an unmatched answer goes to review). Synthetic data only.
"""

import pytest
from bson import ObjectId

from tests.factories.learning import OTHER_SUBJECT, SUBJECT, make_subject
from tests.factories.practice import make_question

ATTEMPTS = "/api/v1/attempts"


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)


@pytest.fixture
def quiz(client, signed_in, db) -> dict:
    ids = {
        "numeric": make_question(
            db, 1, "SHORT", key={"accepted_answers": ["3.1416"], "tolerance": 0.01}
        ),
        "exact": make_question(db, 2, "SHORT", key={"accepted_answers": ["1947"]}),
        "mixed": make_question(
            db, 3, "SHORT", key={"accepted_answers": ["3.1416", "pi"], "tolerance": 0.01}
        ),
    }
    body = {"mode": "QUESTION_BANK", "subject_id": SUBJECT, "question_ids": list(ids.values())}
    response = client.post(ATTEMPTS, json=body, headers=signed_in)
    assert response.status_code == 201, response.text
    return {"id": response.json()["id"], "body": response.json(), **ids}


def put(client, csrf, quiz, name, text, revision=0):
    url = f"{ATTEMPTS}/{quiz['id']}/responses/{quiz[name]}"
    return client.put(url, json={"answer_text": text, "expected_revision": revision}, headers=csrf)


def test_the_quiz_is_told_which_questions_are_numeric(quiz) -> None:
    assert [q["numeric"] for q in quiz["body"]["questions"]] == [True, False, False]


@pytest.mark.parametrize("text", ["3.14", " -2 ", "1,947", "3"])
def test_a_number_is_saved(client, signed_in, quiz, text) -> None:
    response = put(client, signed_in, quiz, "numeric", text)
    assert response.status_code == 200, response.text


@pytest.mark.parametrize("text", ["three", "3.14 cm", "about 3", "1/2", "3.14 3.15"])
def test_a_non_number_is_refused_and_not_stored(client, signed_in, db, quiz, text) -> None:
    response = put(client, signed_in, quiz, "numeric", text)
    assert response.status_code == 422
    field = response.json()["error"]["fields"][0]
    assert (field["path"], field["issue"]) == ("answer_text", "not_a_number")
    attempt = db.attempts.find_one({"_id": ObjectId(quiz["id"])})
    assert attempt["revision"] == 0 and attempt["responses"][0]["answer_text"] is None


def test_a_blank_save_still_clears_the_answer(client, signed_in, quiz) -> None:
    assert put(client, signed_in, quiz, "numeric", "3.14").status_code == 200
    assert put(client, signed_in, quiz, "numeric", "  ", revision=1).status_code == 200


@pytest.mark.parametrize("name", ["exact", "mixed"])
def test_other_short_questions_still_take_any_text(client, signed_in, quiz, name) -> None:
    assert put(client, signed_in, quiz, name, "nineteen forty-seven").status_code == 200
