"""M03: API-14 POST /attempts and API-15 GET /attempts/{id}. Synthetic data only."""

from datetime import timedelta

import pytest
from bson import ObjectId

from tests.conftest import EMAIL
from tests.factories.learning import OTHER_SUBJECT, SUBJECT, T1, T2, make_subject
from tests.factories.practice import make_question, make_rubric, rubric_version_id

ATTEMPTS = "/api/v1/attempts"


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)


def bank(**fields) -> dict:
    return {"mode": "QUESTION_BANK", "subject_id": SUBJECT, **fields}


def start(client, csrf, **fields):
    return client.post(ATTEMPTS, json=bank(**fields), headers=csrf)


def stored(db, attempt_id: str) -> dict:
    return db.attempts.find_one({"_id": ObjectId(attempt_id)})


def test_requires_a_student(client, admin, db) -> None:
    make_question(db, 1)
    assert client.post(ATTEMPTS, json=bank(), headers=admin).status_code == 403


def test_requires_a_session(client) -> None:
    assert client.post(ATTEMPTS, json=bank()).status_code == 401


def test_random_pick_hides_keys(client, signed_in, db) -> None:
    for n in (1, 2, 3):
        make_question(db, n)
    response = start(client, signed_in, question_count=2)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == "IN_PROGRESS"
    assert body["revision"] == 0
    assert body["deadline"] is None and body["time_limit_minutes"] is None
    assert len(body["questions"]) == 2
    question = body["questions"][0]
    assert set(question) == {
        "question_id",
        "version",
        "type",
        "prompt",
        "options",
        "max_mark",
        "word_limit",
        "marking_mode",
        "numeric",
    }
    assert question["options"] == [{"id": "A", "text": "Yes"}, {"id": "B", "text": "No"}]
    text = response.text
    assert "option_id" not in text and "rubric" not in text and "model_answer" not in text


def test_question_ids_keep_their_order(client, signed_in, db) -> None:
    ids = [make_question(db, n) for n in (1, 2, 3)]
    body = start(client, signed_in, question_ids=[ids[2], ids[0]]).json()
    assert [q["question_id"] for q in body["questions"]] == [ids[2], ids[0]]


@pytest.mark.parametrize(
    ("status", "subject"),
    [("DRAFT", SUBJECT), ("WITHDRAWN", SUBJECT), ("PUBLISHED", OTHER_SUBJECT)],
)
def test_unavailable_question_ids_are_refused(client, signed_in, db, status, subject) -> None:
    make_question(db, 1)
    other = make_question(db, 2, status=status, subject_id=subject)
    response = start(client, signed_in, question_ids=[other])
    assert response.status_code == 422
    assert response.json()["error"]["fields"] == [
        {"path": "question_ids", "issue": "question_unavailable"}
    ]


def test_more_than_100_questions_is_a_limit_error(client, signed_in) -> None:
    ids = [f"{n:024x}" for n in range(1, 102)]
    response = start(client, signed_in, question_ids=ids)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "LIMIT_EXCEEDED"


@pytest.mark.parametrize(
    "fields",
    [
        {"question_ids": ["d" * 24, "d" * 24]},
        {"question_count": 0},
        {"question_count": 101},
        {"status": "SUBMITTED"},
        {"user_id": "a" * 24},
        {"deadline": "2030-01-01T00:00:00Z"},
        {"mode": "TOPIC"},
        {"mode": "MOCK_PAPER", "timed": False},
        {"subject_id": "nope"},
    ],
)
def test_bad_requests(client, signed_in, db, fields) -> None:
    make_question(db, 1)
    response = start(client, signed_in, **fields)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_FAILED"


def test_unknown_subject_and_empty_pool(client, signed_in, db) -> None:
    response = start(client, signed_in, subject_id="1" * 24)
    assert response.json()["error"]["fields"][0]["issue"] == "unknown_subject"
    response = start(client, signed_in)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["issue"] == "no_published_questions"


def test_topic_practice_uses_only_those_topics(client, signed_in, db) -> None:
    make_question(db, 1, topic_ids=[T1])
    in_t2 = make_question(db, 2, topic_ids=[T2])
    make_question(db, 3, status="DRAFT", topic_ids=[T2])
    body = start(client, signed_in, mode="TOPIC", topic_ids=[T2]).json()
    assert [q["question_id"] for q in body["questions"]] == [in_t2]
    assert body["topic_ids"] == [T2]


def test_snapshots_freeze_question_and_rubric(client, signed_in, db) -> None:
    make_rubric(db, 1)
    mcq = make_question(db, 1)
    essay_like = make_question(
        db, 2, "DESCRIPTIVE", rubric_version_id=ObjectId(rubric_version_id(1))
    )
    body = start(client, signed_in, question_ids=[mcq, essay_like]).json()
    # Later edits to the live documents must not reach the attempt.
    db.question_versions.update_many({}, {"$set": {"prompt": "edited", "key": {}}})
    db.rubric_versions.update_many({}, {"$set": {"status": "WITHDRAWN"}})
    document = stored(db, body["id"])
    first, second = document["snapshots"]
    assert first["key"] == {"option_id": "A"} and first["prompt"] == "Synthetic question 1?"
    assert first["rubric_state"] == "NOT_APPLICABLE" and first["rubric"] is None
    assert second["rubric_state"] == "OK"
    assert second["rubric"]["status"] == "PUBLISHED"
    assert second["rubric"]["concepts"][0]["id"] == "c1"
    assert second["version_id"] == ObjectId("f" + "0" * 22 + "2")
    assert document["active"] is True and document["overall_mark"] is None
    assert document["max_mark"] == 21.0
    assert [r["saved_at"] for r in document["responses"]] == [None, None]
    owner = db.users.find_one({"email_normalized": EMAIL})["_id"]
    assert document["user_id"] == owner
    assert client.get(f"{ATTEMPTS}/{body['id']}").json()["questions"][0]["prompt"] == (
        "Synthetic question 1?"
    )


def test_a_new_attempt_freezes_the_declared_mode(client, signed_in, db) -> None:
    """BR-05 / D51: an older essay version stored as SEMANTIC is frozen as REVIEWER."""
    mcq = make_question(db, 1)
    essay = make_question(db, 2, "ESSAY")
    assert db.question_versions.find_one({"type": "ESSAY"})["assessment_mode"] == "SEMANTIC"
    body = start(client, signed_in, question_ids=[mcq, essay]).json()
    modes = [s["assessment_mode"] for s in stored(db, body["id"])["snapshots"]]
    assert modes == ["OBJECTIVE", "REVIEWER"]
    shown = [q["marking_mode"] for q in client.get(f"{ATTEMPTS}/{body['id']}").json()["questions"]]
    assert shown == ["AUTOMATIC", "REVIEWER"]


@pytest.mark.parametrize(
    ("rubric_status", "rubric_type", "expected"),
    [("DRAFT", "DESCRIPTIVE", "NOT_PUBLISHED"), ("PUBLISHED", "ESSAY", "TYPE_MISMATCH")],
)
def test_unusable_rubric_is_not_frozen(
    client, signed_in, db, rubric_status, rubric_type, expected
) -> None:
    make_rubric(db, 1, rubric_type, rubric_status)
    make_question(db, 1, "DESCRIPTIVE", rubric_version_id=ObjectId(rubric_version_id(1)))
    make_question(db, 2, "DESCRIPTIVE", rubric_version_id=ObjectId("7" * 24))
    body = start(client, signed_in, question_count=2).json()
    states = {s["question_id"]: s for s in stored(db, body["id"])["snapshots"]}
    assert states[ObjectId("d" + "0" * 22 + "1")]["rubric_state"] == expected
    assert states[ObjectId("d" + "0" * 22 + "2")]["rubric_state"] == "MISSING"
    assert all(s["rubric"] is None for s in states.values())


def test_timed_attempt_gets_a_server_deadline(client, signed_in, db) -> None:
    make_question(db, 1)
    make_question(db, 2, "DESCRIPTIVE")
    body = start(client, signed_in, timed=True, question_count=2).json()
    # 1 MCQ mark x 1.5 min + 20 written marks x 1.8 min = 37.5, rounded up.
    assert body["time_limit_minutes"] == 38
    document = stored(db, body["id"])
    assert document["deadline"] - document["started_at"] == timedelta(minutes=38)


def test_one_open_attempt_per_subject(client, signed_in, db) -> None:
    make_question(db, 1)
    make_question(db, 2, subject_id=OTHER_SUBJECT)
    first = start(client, signed_in).json()["id"]
    again = start(client, signed_in)
    assert again.status_code == 409
    assert again.json()["error"]["code"] == "ATTEMPT_ACTIVE"
    assert first in again.json()["error"]["message"]
    assert start(client, signed_in, subject_id=OTHER_SUBJECT).status_code == 201
    # A practice attempt needs an answer before it can be submitted (FR-023).
    qid = stored(db, first)["snapshots"][0]["question_id"]
    saved = client.put(
        f"{ATTEMPTS}/{first}/responses/{qid}",
        json={"selected_option_id": "A", "expected_revision": 0},
        headers=signed_in,
    )
    assert saved.status_code == 200
    assert client.post(f"{ATTEMPTS}/{first}/submit", headers=signed_in).status_code == 202
    assert start(client, signed_in).status_code == 201


def test_an_expired_open_attempt_does_not_block_a_new_one(client, signed_in, db) -> None:
    make_question(db, 1)
    old = start(client, signed_in, timed=True).json()["id"]
    past = stored(db, old)["started_at"] - timedelta(hours=1)
    db.attempts.update_one({"_id": ObjectId(old)}, {"$set": {"deadline": past}})
    assert start(client, signed_in).status_code == 201
    closed = stored(db, old)
    assert closed["status"] == "SUBMITTED" and closed["submission_reason"] == "DEADLINE"
    assert closed["submitted_at"] == past


def test_resume_shows_saved_answers_and_server_time(client, signed_in, db) -> None:
    make_question(db, 1)
    body = start(client, signed_in).json()
    qid = body["questions"][0]["question_id"]
    detail = client.get(f"{ATTEMPTS}/{body['id']}").json()
    assert detail["responses"] == [] and detail["server_time"]
    client.put(
        f"{ATTEMPTS}/{body['id']}/responses/{qid}",
        json={"selected_option_id": "B", "expected_revision": 0},
        headers=signed_in,
    )
    detail = client.get(f"{ATTEMPTS}/{body['id']}").json()
    assert detail["revision"] == 1
    [saved] = detail["responses"]
    assert saved["question_id"] == qid and saved["selected_option_id"] == "B"
    assert detail["submitted_at"] is None and "key" not in detail["questions"][0]


def test_someone_elses_attempt_is_not_found(client, signed_in, register, login, db) -> None:
    make_question(db, 1)
    attempt_id = start(client, signed_in).json()["id"]
    register(email="student2@example.test")
    csrf = {"X-CSRF-Token": login(email="student2@example.test").json()["csrf_token"]}
    assert client.get(f"{ATTEMPTS}/{attempt_id}").status_code == 404
    assert client.post(f"{ATTEMPTS}/{attempt_id}/submit", headers=csrf).status_code == 404
    assert client.get(f"{ATTEMPTS}/not-an-id").status_code == 404
    assert client.get(f"{ATTEMPTS}/{'0' * 24}").status_code == 404
