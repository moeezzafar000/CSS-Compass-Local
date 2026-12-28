"""A1-A14: API-20 GET /me/recommendations on a real `_test` database (M04.md section 9)."""

from datetime import timedelta

import pytest
from bson import ObjectId

from tests.conftest import EMAIL
from tests.factories.learning import (
    BASE_TIME,
    OTHER_SUBJECT,
    SUBJECT,
    T1,
    T2,
    T3,
    T4,
    A,
    make_marked_attempt,
    make_resource,
    make_subject,
    make_topic,
    oid,
    open_resource,
    question,
    seed_catalogue,
    seed_worked_example,
)

URL = "/api/v1/me/recommendations"
LEARNING_COLLECTIONS = ("attempts", "evaluations", "subjects", "topics", "activity_events")


@pytest.fixture(autouse=True)
def _clean(db) -> None:
    for name in LEARNING_COLLECTIONS:
        db.drop_collection(name)


@pytest.fixture
def user_id(db, signed_in) -> ObjectId:
    return db.users.find_one({"email_normalized": EMAIL})["_id"]


@pytest.fixture
def worked(db, user_id) -> ObjectId:
    seed_catalogue(db)
    seed_worked_example(db, user_id)
    return user_id


def summary(body: dict) -> list[tuple]:
    return [
        (
            item["topic_id"],
            item["reason"],
            item["label"],
            item["evidence_count"],
            [(r["id"], r["rank"]) for r in item["resources"]],
        )
        for item in body["items"]
    ]


WORKED_RESULT = [
    (T2, "WEAK_TOPIC", "NEEDS_PRACTICE", 4, [(A[1], 0.8), (A[3], 0.7)]),
    (T1, "WEAK_TOPIC", "DEVELOPING", 3, [(A[4], 0.7), (A[5], 0.3)]),
    (T3, "NOT_PRACTISED", "INSUFFICIENT_EVIDENCE", 1, [(A[6], 0.7)]),
]


def test_a1_requires_a_session(client) -> None:
    response = client.get(URL)
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_a2_new_student_gets_a_syllabus_order_cold_start(private_result, client, db, user_id) -> None:
    seed_catalogue(db)
    make_subject(db, OTHER_SUBJECT, group="OPTIONAL", order=0)
    make_topic(db, oid("b", 9), OTHER_SUBJECT)
    make_resource(db, oid("a", 9), "NOTE", [oid("b", 9)], OTHER_SUBJECT)
    body = private_result(client.get(URL).json())
    assert (body["cold_start"], body["rule_version"]) == (True, "M04-R1")
    assert body["message"].startswith("Starting suggestion")
    # Syllabus order T1, T2, T3; NOTE before MODEL_ANSWER; the OPTIONAL subject is left out.
    assert [(i["topic_id"], [r["id"] for r in i["resources"]]) for i in body["items"]] == [
        (T1, [A[4], A[5]]),
        (T2, [A[1], A[3]]),
        (T3, [A[6]]),
    ]
    for item in body["items"]:
        assert item["smoothed_score"] is None and item["method"] is None
        assert (item["label"], item["evidence_count"], item["s_rank"]) == (None, 0, 0.5)
        assert item["reason"] == "NOT_PRACTISED"
        assert all(r["rank"] is None and r["inputs"] is None for r in item["resources"])


def test_a3_worked_example(private_result, client, worked) -> None:
    response = client.get(URL)
    assert response.status_code == 200
    body = private_result(response.json())
    assert (body["cold_start"], body["rule_version"]) == (False, "M04-R1")
    assert summary(body) == WORKED_RESULT
    t2, t1, t3 = body["items"]
    assert (t2["smoothed_score"], t2["s_rank"], t2["method"]) == (0.3333, 0.3333, "OBJECTIVE")
    assert (t2["focus_question_type"], t2["subject_id"]) == ("MCQ", SUBJECT)
    assert t2["practice"] == {"subject_id": SUBJECT, "topic_ids": [T2]}
    assert t2["resources"][0]["inputs"] == {"need": 0.6667, "type_match": 1, "not_opened": 1}
    assert t2["resources"][1]["inputs"] == {"need": 0.6667, "type_match": 1, "not_opened": 0}
    assert (t1["smoothed_score"], t1["focus_question_type"]) == (0.5, "SHORT")
    assert (t3["smoothed_score"], t3["s_rank"]) == (0.6667, 0.5)


def test_a4_unfinished_attempts_do_not_count(private_result, client, db, worked) -> None:
    for status in ("SUBMITTED", "EVALUATING", "EVALUATION_FAILED", "IN_PROGRESS"):
        for n in (8, 9):  # would make T3 weak and T4 not strong if counted
            item = {"question_id": question(n), "type": "MCQ", "topic_ids": [T3 if n == 8 else T4]}
            make_marked_attempt(
                db, worked, [item | {"max_mark": 1, "mark": 0}], status=status,
                submitted_at=BASE_TIME + timedelta(days=5),
            )  # fmt: skip
    pending = {"question_id": question(20), "type": "ESSAY", "topic_ids": [T3], "max_mark": 20}
    make_marked_attempt(db, worked, [pending | {"mark": None, "method": "HUMAN_REVIEW"}])
    semantic = pending | {"question_id": question(21), "mark": 2, "method": "SEMANTIC_FEEDBACK"}
    make_marked_attempt(db, worked, [semantic])
    assert summary(private_result(client.get(URL).json())) == WORKED_RESULT


def test_re_evaluation_uses_the_highest_revision(client, db, user_id) -> None:
    seed_catalogue(db)
    items = [
        {"question_id": question(n), "type": "MCQ", "topic_ids": [T4], "max_mark": 1, "mark": 1}
        for n in (1, 2, 3)
    ]
    make_marked_attempt(db, user_id, items, revisions=2)  # revision 1 has all zeros
    body = client.get(URL).json()
    assert T4 not in [i["topic_id"] for i in body["items"]]  # STRONG on revision 2


def test_a5_other_students_never_affect_the_result(private_result, client, db, worked) -> None:
    stranger = ObjectId()
    for n in (1, 4, 5, 6, 7, 8):
        item = {"question_id": question(n), "type": "MCQ", "topic_ids": [T2], "max_mark": 1}
        make_marked_attempt(
            db, stranger, [item | {"mark": 1}], submitted_at=BASE_TIME + timedelta(days=9)
        )
    open_resource(db, stranger, A[1])
    open_resource(db, stranger, A[4])
    body = private_result(client.get(URL).json())
    assert summary(body) == WORKED_RESULT
    assert str(stranger) not in str(body)


def test_a6_only_published_resources_appear(private_result, client, db, worked) -> None:
    for n, status in ((11, "DRAFT"), (12, "PENDING_REVIEW"), (13, "WITHDRAWN"), (14, "REJECTED")):
        make_resource(db, oid("a", n), "NOTE", [T2], status=status)
    body = private_result(client.get(URL).json())
    assert summary(body) == WORKED_RESULT
    db.resources.update_one({"_id": ObjectId(A[1])}, {"$set": {"status": "WITHDRAWN"}})
    ids = [r["id"] for i in client.get(URL).json()["items"] for r in i["resources"]]
    assert A[1] not in ids
    assert A[2] in ids  # T2 now has room for the PAPER


def test_a7_opening_a_resource_lowers_its_rank_by_exactly_point_one(private_result, client, db, worked) -> None:
    def rank_of_a1() -> float:
        body = private_result(client.get(URL).json())
        return next(r["rank"] for i in body["items"] for r in i["resources"] if r["id"] == A[1])

    before = rank_of_a1()
    open_resource(db, worked, A[1], event="DOWNLOADED")
    assert round(before - rank_of_a1(), 4) == 0.1


def test_a8_strong_topic_is_not_recommended(client, worked) -> None:
    body = client.get(URL).json()
    assert T4 not in [i["topic_id"] for i in body["items"]]
    assert A[7] not in str(body)


def test_a9_question_type_filter(private_result, client, worked) -> None:
    body = private_result(client.get(URL, params={"question_type": "MCQ"}).json())
    by_topic = {i["topic_id"]: i for i in body["items"]}
    assert by_topic[T2]["reason"] == "TYPE_WEAKNESS"
    assert by_topic[T2]["evidence_count"] == 4
    assert by_topic[T2]["focus_question_type"] == "MCQ"
    # T1 has only SHORT evidence, so under the MCQ filter it is untried.
    assert (by_topic[T1]["reason"], by_topic[T1]["evidence_count"]) == ("NOT_PRACTISED", 0)
    assert by_topic[T1]["smoothed_score"] is None


def test_date_filter_is_from_inclusive_to_exclusive(client, worked) -> None:
    # Only the first mark (q1 at BASE_TIME, 1/5) falls in [BASE_TIME, BASE_TIME + 1h).
    params = {"from": BASE_TIME.isoformat(), "to": (BASE_TIME + timedelta(hours=1)).isoformat()}
    body = client.get(URL, params=params).json()
    by_topic = {i["topic_id"]: i for i in body["items"]}
    assert by_topic[T1]["evidence_count"] == 1
    assert T2 not in by_topic or by_topic[T2]["evidence_count"] == 0
    # A window before any practice is a cold start.
    early = {"to": BASE_TIME.isoformat()}
    assert client.get(URL, params=early).json()["cold_start"] is True


@pytest.mark.parametrize(
    "params",
    [
        {"question_type": "FOO"},
        {"from": "2026-12-02T00:00:00Z", "to": "2026-12-01T00:00:00Z"},
        {"from": "2026-12-01T00:00:00Z", "to": "2026-12-01T00:00:00Z"},
        {"subject_id": "abc"},
        {"score": "1"},
    ],
)
def test_a10_bad_filters_are_422(client, user_id, params) -> None:
    response = client.get(URL, params=params)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_FAILED"
    assert error["fields"]


def test_a11_unknown_subject_is_404(client, user_id) -> None:
    response = client.get(URL, params={"subject_id": oid("c", 99)})
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_a12_subject_without_published_resources_is_empty(client, db, worked) -> None:
    make_subject(db, OTHER_SUBJECT, order=2)
    make_topic(db, oid("b", 9), OTHER_SUBJECT)
    make_resource(db, oid("a", 9), "NOTE", [oid("b", 9)], OTHER_SUBJECT, status="DRAFT")
    item = {"question_id": question(30), "type": "MCQ", "topic_ids": [oid("b", 9)], "max_mark": 1}
    make_marked_attempt(db, worked, [item | {"mark": 0}], subject_id=OTHER_SUBJECT)
    response = client.get(URL, params={"subject_id": OTHER_SUBJECT})
    assert response.status_code == 200
    assert response.json()["items"] == []
    assert response.json()["message"]


@pytest.mark.parametrize("seeded", [True, False])
def test_a13_every_resource_carries_its_inputs_or_it_is_a_cold_start(
    private_result, client, db, user_id, seeded
) -> None:
    seed_catalogue(db)
    if seeded:
        seed_worked_example(db, user_id)
    body = private_result(client.get(URL).json())
    assert body["items"]
    for item in body["items"]:
        for resource in item["resources"]:
            has_inputs = resource["rank"] is not None and resource["inputs"] is not None
            assert has_inputs or body["cold_start"]
    assert body["cold_start"] is not seeded


def test_a14_no_answer_keys_or_private_fields_leak(client, worked) -> None:
    text = client.get(URL).text
    for secret in ("SECRET-KEY-DO-NOT-LEAK", "key", "file_key", "body_markdown", "user_id"):
        assert secret not in text
    assert str(worked) not in text
