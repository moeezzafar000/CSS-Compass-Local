"""A1.19 (FR-064): every recommendation answer is stored, and reopening it explains it as it
was made. Synthetic data on a real `_test` database."""

import json
from datetime import timedelta

import pytest
from bson import ObjectId
from pymongo.errors import PyMongoError

from app.repositories import recommendation_snapshots
from tests.conftest import EMAIL
from tests.factories.learning import (
    BASE_TIME,
    SUBJECT,
    T1,
    T2,
    T3,
    A,
    make_marked_attempt,
    question,
    seed_catalogue,
    seed_worked_example,
)

URL = "/api/v1/me/recommendations"
RECORDS = f"{URL}/records"
OTHER = "student2@example.test"
COLLECTIONS = ("attempts", "evaluations", "subjects", "topics", "activity_events")


@pytest.fixture(autouse=True)
def _clean(db) -> None:
    for name in (*COLLECTIONS, "recommendation_snapshots"):
        db.drop_collection(name)
    recommendation_snapshots.ensure_indexes.cache_clear()
    recommendation_snapshots.ensure_indexes()


@pytest.fixture
def user_id(db, signed_in) -> ObjectId:
    return db.users.find_one({"email_normalized": EMAIL})["_id"]


@pytest.fixture
def worked(db, user_id) -> ObjectId:
    seed_catalogue(db)
    seed_worked_example(db, user_id)
    return user_id


def stored(db) -> list[dict]:
    return list(db.recommendation_snapshots.find())


def test_an_answer_is_stored_once_with_its_reasons(client, db, worked) -> None:
    body = client.get(URL).json()
    assert body["snapshot_id"] and body["recorded_at"]
    [record] = stored(db)
    assert str(record["_id"]) == body["snapshot_id"] and record["user_id"] == worked
    assert (record["rule_version"], record["schema_version"]) == ("M04-R1", 2)
    assert record["cold_start"] is False and len(record["items"]) == 3
    assert record["method"]["weights"] == {"need": 0.6, "type_match": 0.3, "not_opened": 0.1}
    weak = record["items"][0]
    assert (weak["topic_id"], weak["reason"], weak["label"]) == (T2, "WEAK_TOPIC", "NEEDS_PRACTICE")
    assert (weak["evidence_count"], weak["smoothed_score"], weak["s_rank"]) == (4, 0.3333, 0.3333)
    assert len(weak["evidence"]) == 4  # the four marked answers that counted
    assert weak["resources"][0] == {
        "resource_id": A[1],
        "type": "NOTE",
        "revision": 1,
        "rank": 0.8,
        "inputs": {"need": 0.6667, "type_match": 1, "not_opened": 1},
    }


def test_the_same_answer_twice_is_one_record_and_keeps_the_first_time(client, db, worked) -> None:
    first = client.get(URL).json()
    second = client.get(URL).json()
    assert first["snapshot_id"] == second["snapshot_id"]
    assert first["recorded_at"] == second["recorded_at"]
    assert len(stored(db)) == 1


def test_a_different_filter_or_new_marks_make_a_new_record(client, db, worked) -> None:
    first = client.get(URL).json()["snapshot_id"]
    by_type = client.get(URL, params={"question_type": "MCQ"}).json()["snapshot_id"]
    item = {"question_id": question(30), "type": "MCQ", "topic_ids": [T3], "max_mark": 1, "mark": 0}
    make_marked_attempt(db, worked, [item], submitted_at=BASE_TIME + timedelta(days=3))
    after = client.get(URL).json()["snapshot_id"]
    assert len({first, by_type, after}) == 3 and len(stored(db)) == 3


def test_reopening_explains_the_original_after_the_history_changes(private_result, client, db, worked) -> None:
    before = client.get(URL).json()
    record_id = before["snapshot_id"]
    first = private_result(client.get(f"{RECORDS}/{record_id}").json())
    # The history changes completely: every attempt and result goes.
    db.attempts.delete_many({})
    db.evaluations.delete_many({})
    now = client.get(URL).json()
    assert now["cold_start"] is True and now["snapshot_id"] != record_id
    again = private_result(client.get(f"{RECORDS}/{record_id}").json())
    assert again == first  # the stored explanation, not a new calculation
    assert again["cold_start"] is False and again["rule_version"] == "M04-R1"
    t2 = again["items"][0]
    assert (t2["topic_id"], t2["reason"], t2["label"], t2["evidence_count"]) == (
        T2,
        "WEAK_TOPIC",
        "NEEDS_PRACTICE",
        4,
    )
    assert t2["smoothed_score"] == 0.3333 and t2["method"] == "OBJECTIVE"
    assert t2["topic_name"] and t2["subject_name"]
    assert [r["resource_id"] for r in t2["resources"]] == [A[1], A[3]]
    assert t2["resources"][0]["inputs"] == {"need": 0.6667, "type_match": 1, "not_opened": 1}
    assert {ref["evaluation_revision"] for ref in t2["evidence"]} == {1}
    assert all(ref["attempt_id"] and ref["question_id"] for ref in t2["evidence"])


def test_a_withdrawn_resource_is_suppressed_when_the_record_is_reopened(private_result, client, db, worked) -> None:
    record_id = client.get(URL).json()["snapshot_id"]
    db.resources.update_one({"_id": ObjectId(A[1])}, {"$set": {"status": "WITHDRAWN"}})
    record = private_result(client.get(f"{RECORDS}/{record_id}").json())
    [gone, kept] = record["items"][0]["resources"]
    assert gone["resource_id"] == A[1]
    assert (gone["available"], gone["title"]) == (False, None)
    assert gone["rank"] == 0.8  # the explanation stays; only the link goes
    assert kept["available"] is True and kept["title"]
    assert "Resource 01" not in json.dumps(record)  # the withdrawn title is not leaked
    assert A[1] not in [r["id"] for i in client.get(URL).json()["items"] for r in i["resources"]]


def test_an_edited_resource_is_flagged_as_changed(client, db, worked) -> None:
    record_id = client.get(URL).json()["snapshot_id"]
    db.resources.update_one({"_id": ObjectId(A[3])}, {"$set": {"revision": 4}})
    resources = client.get(f"{RECORDS}/{record_id}").json()["items"][0]["resources"]
    assert [(r["resource_id"], r["changed"]) for r in resources] == [(A[1], False), (A[3], True)]
    assert resources[1]["revision"] == 1  # what it was when ranked


def test_a_record_holds_references_and_numbers_never_answer_text(client, db, worked) -> None:
    secret = "PRIVATE-SYNTHETIC-ANSWER-TEXT"
    db.attempts.update_many({}, {"$set": {"responses": [{"answer_text": secret}]}})
    client.get(URL)
    text = json.dumps(stored(db), default=str)
    assert secret not in text
    for forbidden in ("answer_text", "prompt", "SECRET-KEY-DO-NOT-LEAK", '"mark"', "max_mark"):
        assert forbidden not in text


def test_the_client_never_receives_the_internal_fields(client, db, worked) -> None:
    for url in (URL, "/api/v1/me/next-action"):
        text = client.get(url).text
        assert '"evidence"' not in text and '"revision"' not in text


def test_students_see_only_their_own_records(client, db, register, login, worked) -> None:
    mine = client.get(URL).json()["snapshot_id"]
    assert register(email=OTHER).status_code == 201
    assert login(email=OTHER).status_code == 200
    assert client.get(f"{RECORDS}/{mine}").status_code == 404
    assert client.get(RECORDS).json() == {"items": [], "page": 1, "page_size": 20, "total": 0}
    # Their own answer is a separate record with its own id.
    assert client.get(URL).json()["snapshot_id"] not in (None, mine)
    assert client.get(f"{RECORDS}/{mine}").status_code == 404
    assert login(email=EMAIL).status_code == 200
    assert client.get(f"{RECORDS}/{mine}").status_code == 200
    assert [r["id"] for r in client.get(RECORDS).json()["items"]] == [mine]


def test_records_need_a_session_and_a_real_id(client, signed_in, db) -> None:
    assert client.get(f"{RECORDS}/not-an-id").status_code == 404
    assert client.get(f"{RECORDS}/{ObjectId()}").status_code == 404


def test_records_require_sign_in(client) -> None:
    for url in (RECORDS, f"{RECORDS}/{ObjectId()}"):
        response = client.get(url)
        assert response.status_code == 401
        assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_the_list_is_newest_first_with_a_true_total(client, db, worked) -> None:
    first = client.get(URL).json()["snapshot_id"]
    second = client.get(URL, params={"question_type": "MCQ"}).json()["snapshot_id"]
    body = client.get(RECORDS).json()
    assert body["total"] == 2 and [r["id"] for r in body["items"]] == [second, first]
    assert body["items"][0]["scope"]["question_type"] == "MCQ"
    assert body["items"][0]["suggestions"] >= 1 and "items" not in body["items"][0]
    page = client.get(RECORDS, params={"page": 2, "page_size": 1}).json()
    assert [r["id"] for r in page["items"]] == [first] and page["total"] == 2


def test_a_cold_start_is_stored_with_its_reason(private_result, client, db, user_id) -> None:
    seed_catalogue(db)
    body = client.get(URL).json()
    record = private_result(client.get(f"{RECORDS}/{body['snapshot_id']}").json())
    assert record["cold_start"] is True and record["message"].startswith("Starting suggestion")
    assert {i["reason"] for i in record["items"]} == {"NOT_PRACTISED"}
    assert all(i["evidence"] == [] and i["evidence_count"] == 0 for i in record["items"])
    assert all(r["rank"] is None for i in record["items"] for r in i["resources"])


def test_an_answer_with_no_suggestions_stores_nothing(client, db, user_id) -> None:
    body = client.get(URL).json()  # no catalogue at all
    assert body["items"] == [] and body["snapshot_id"] is None and stored(db) == []


def test_a_failed_store_still_returns_the_suggestions(client, db, worked, monkeypatch, caplog):
    def broken(*args, **kwargs):
        raise PyMongoError("synthetic failure")

    monkeypatch.setattr(recommendation_snapshots, "store_once", broken)
    body = client.get(URL).json()
    assert body["snapshot_id"] is None and body["recorded_at"] is None
    assert len(body["items"]) == 3
    assert "not stored" in caplog.text and "synthetic failure" not in caplog.text


def test_evidence_items_carry_their_attempt(db, worked) -> None:
    from app.services import evidence

    scored = evidence.load_scored_items(worked)
    attempt_ids = {str(a["_id"]) for a in db.attempts.find()}
    assert scored and {item.attempt_id for item in scored} <= attempt_ids


def test_the_record_belongs_to_the_students_private_records() -> None:
    from app.repositories import private_records

    assert ("recommendation_snapshots", "user_id") in private_records.BY_USER


def test_subject_scope_is_kept_in_the_record(client, db, worked) -> None:
    body = client.get(URL, params={"subject_id": SUBJECT}).json()
    record = client.get(f"{RECORDS}/{body['snapshot_id']}").json()
    assert record["scope"]["subject_id"] == SUBJECT
    assert (T1 in [i["topic_id"] for i in record["items"]]) is True
