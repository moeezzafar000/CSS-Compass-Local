import pytest
from bson import ObjectId

from tests.content_samples import QUESTIONS, RUBRIC, mcq, written


def create(client, headers, body):
    return client.post(QUESTIONS, json=body, headers=headers)


def test_create_mcq_stores_a_draft_with_its_key(client, admin, db) -> None:
    response = create(client, admin, mcq())
    assert response.status_code == 201
    body = response.json()
    assert (body["version"], body["status"]) == (1, "DRAFT")
    stored = db.question_versions.find_one({"_id": ObjectId(body["id"])})
    assert stored["question_id"] == ObjectId(body["question_id"])
    assert stored["key"] == {"option_id": "b"}
    assert (stored["assessment_mode"], stored["generated"]) == ("OBJECTIVE", False)
    assert (stored["revision"], stored["max_mark"]) == (1, 1.0)
    assert "key" not in body


@pytest.mark.parametrize(
    ("body", "mode"),
    [
        ({**written("SHORT"), "key": {"accepted_answers": ["1947"]}}, "OBJECTIVE"),
        (written("DESCRIPTIVE"), "SEMANTIC"),
        (written("ANALYTICAL", key={"model_answer": "Synthetic."}), "SEMANTIC"),
        (written("COMPREHENSION"), "SEMANTIC"),
        (written("ESSAY", word_limit=3000), "REVIEWER"),
        (written("PRECIS", word_limit=500), "REVIEWER"),
    ],
    ids=["short", "descriptive", "analytical", "comprehension", "essay", "precis"],
)
def test_create_each_type(client, admin, db, body, mode) -> None:
    if body["type"] == "SHORT":
        del body["rubric_version_id"]
    response = create(client, admin, body)
    assert response.status_code == 201, response.text
    stored = db.question_versions.find_one()
    assert stored["assessment_mode"] == mode
    expected = None if body["type"] == "SHORT" else ObjectId(RUBRIC)
    assert stored["rubric_version_id"] == expected


def without(body: dict, name: str) -> dict:
    return {k: v for k, v in body.items() if k != name}


@pytest.mark.parametrize(
    ("body", "path"),
    [
        (mcq(key={"option_id": "z"}), "MCQ.key"),
        (mcq(options=[{"id": "a", "text": "x"}]), "MCQ.options"),
        (mcq(options=[{"id": "a", "text": "x"}, {"id": "a", "text": "y"}]), "MCQ.options"),
        (without(mcq(), "options"), "MCQ.options"),
        (mcq(max_mark=0), "MCQ.max_mark"),
        (mcq(max_mark=101), "MCQ.max_mark"),
        (mcq(status="PUBLISHED"), "MCQ.status"),
        (mcq(generated=True), "MCQ.generated"),
        (mcq(assessment_mode="SEMANTIC"), "MCQ.assessment_mode"),
        (without(written("DESCRIPTIVE"), "rubric_version_id"), "DESCRIPTIVE.rubric_version_id"),
        (written("DESCRIPTIVE", options=[]), "DESCRIPTIVE.options"),
        (written("ESSAY"), "ESSAY.word_limit"),
        (written("ESSAY", word_limit=3001), "ESSAY.word_limit"),
        (written("PRECIS", word_limit=501), "PRECIS.word_limit"),
        (mcq(type="RIDDLE"), "body"),
    ],
)
def test_invalid_question_is_422(client, admin, db, body, path) -> None:
    response = create(client, admin, body)
    assert response.status_code == 422
    assert path in [f["path"] for f in response.json()["error"]["fields"]]
    assert db.question_versions.count_documents({}) == 0


# ---- A1.12 (issue 44): declared numeric tolerance on SHORT keys (FR-049, Alg 5.7 step 03) ----


def short_body(key: dict) -> dict:
    body = {**written("SHORT"), "key": key}
    del body["rubric_version_id"]
    return body


def test_short_key_stores_a_declared_tolerance_and_omits_an_undeclared_one(
    client, admin, db
) -> None:
    declared = create(
        client, admin, short_body({"accepted_answers": ["3.1416"], "tolerance": 0.01})
    )
    exact = create(client, admin, short_body({"accepted_answers": ["1947"]}))
    assert declared.status_code == exact.status_code == 201
    keys = {str(doc["_id"]): doc["key"] for doc in db.question_versions.find({}, {"key": 1})}
    assert keys[declared.json()["id"]] == {"accepted_answers": ["3.1416"], "tolerance": 0.01}
    assert keys[exact.json()["id"]] == {"accepted_answers": ["1947"]}  # shape unchanged


@pytest.mark.parametrize(
    "key",
    [
        {"accepted_answers": ["3.1416"], "tolerance": 0},
        {"accepted_answers": ["3.1416"], "tolerance": -0.01},
        {"accepted_answers": ["3.1416"], "tolerance": "0.01"},
        {"accepted_answers": ["3.1416"], "tolerance": True},
        # At or above the value, 0 would be accepted: refused as a likely typo.
        {"accepted_answers": ["3.1416"], "tolerance": 3.1416},
        {"accepted_answers": ["3.1416", "1947"], "tolerance": 5},
        # No accepted answer is a plain number.
        {"accepted_answers": ["Lahore"], "tolerance": 0.1},
        {"accepted_answers": ["10 N"], "tolerance": 0.1},
    ],
    ids=["zero", "negative", "string", "bool", "equal-to-value", "above-smallest", "text", "unit"],
)
def test_invalid_tolerance_is_422(client, admin, db, key) -> None:
    response = create(client, admin, short_body(key))
    assert response.status_code == 422, response.text
    assert any(f["path"].startswith("SHORT.key") for f in response.json()["error"]["fields"])
    assert db.question_versions.count_documents({}) == 0


def test_tolerance_is_refused_on_other_question_types(client, admin, db) -> None:
    body = mcq(key={"option_id": "b", "tolerance": 0.1})
    assert create(client, admin, body).status_code == 422
