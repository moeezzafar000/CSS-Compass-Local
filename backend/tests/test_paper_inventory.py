"""M06 FR-031/FR-032 (D53): the paper inventory and what the trends page says about it.

Admins record a held paper's real question count, or that a paper is unavailable and why.
The trends read then names the partly recorded and the unavailable papers, and discloses
questions tagged with several topics. Synthetic records only.
"""

import pytest
from bson import ObjectId

from tests.factories.learning import OTHER_SUBJECT, SUBJECT, T1, T2, make_subject, make_topic

INVENTORY = "/api/v1/admin/paper-inventory"
TRENDS = "/api/v1/topics/trends"
_counter = iter(range(1, 100_000))


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics", "paper_inventory"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)
    for order, topic in enumerate((T1, T2), start=1):
        make_topic(db, topic, order=order)


def add(db, year: int, number: int, topics=(T1,)) -> None:
    n = next(_counter)
    db.question_versions.insert_one(
        {
            "_id": ObjectId(f"f{n:023x}"),
            "question_id": ObjectId(f"e{n:023x}"),
            "version": 1,
            "status": "PUBLISHED",
            "subject_id": ObjectId(SUBJECT),
            "topic_ids": [ObjectId(t) for t in topics],
            "past_paper": {"year": year, "question_no": number},
        }
    )


def put(client, headers, year: int, body: dict, subject: str = SUBJECT):
    return client.put(f"{INVENTORY}/{subject}/{year}", json=body, headers=headers)


def trends(client) -> dict:
    response = client.get(TRENDS, params={"subject_id": SUBJECT})
    assert response.status_code == 200, response.text
    return response.json()


def test_admin_records_list_change_and_delete(client, admin, db) -> None:
    created = put(client, admin, 2021, {"status": "RECORDED", "expected_questions": 8})
    assert created.status_code == 200, created.text
    assert created.json()["expected_questions"] == 8
    missing = {"status": "UNAVAILABLE", "reason": "  No copy found on the FPSC site.  "}
    assert put(client, admin, 2019, missing).json()["reason"] == "No copy found on the FPSC site."
    changed = put(client, admin, 2021, {"status": "RECORDED", "expected_questions": 7})
    assert changed.json()["expected_questions"] == 7
    listed = client.get(f"{INVENTORY}/{SUBJECT}").json()
    assert [(r["year"], r["status"]) for r in listed] == [(2019, "UNAVAILABLE"), (2021, "RECORDED")]
    assert db.paper_inventory.count_documents({}) == 2
    assert client.delete(f"{INVENTORY}/{SUBJECT}/2019", headers=admin).status_code == 204
    assert client.delete(f"{INVENTORY}/{SUBJECT}/2019", headers=admin).status_code == 404


@pytest.mark.parametrize(
    "body",
    [
        {"status": "UNAVAILABLE"},
        {"status": "UNAVAILABLE", "reason": "   "},
        {"status": "UNAVAILABLE", "reason": "Lost", "expected_questions": 8},
        {"status": "RECORDED", "expected_questions": 0},
        {"status": "RECORDED", "expected_questions": 100},
        {"status": "RECORDED", "expected_questions": "8"},
        {"status": "RECORDED", "reason": "x" * 301},
        {"status": "MAYBE"},
        {"status": "RECORDED", "extra": 1},
    ],
)
def test_bad_records_are_refused(client, admin, body) -> None:
    assert put(client, admin, 2021, body).status_code == 422


def test_unknown_subject_or_year_is_not_found(client, admin) -> None:
    body = {"status": "RECORDED"}
    assert put(client, admin, 2021, body, subject="0" * 24).status_code == 404
    assert put(client, admin, 1800, body).status_code == 404


def test_students_cannot_read_or_change_the_inventory(client, signed_in) -> None:
    assert put(client, signed_in, 2021, {"status": "RECORDED"}).status_code == 403
    assert client.get(f"{INVENTORY}/{SUBJECT}").status_code == 403


def test_trends_show_the_real_paper_size_and_partly_recorded_papers(client, admin, db) -> None:
    for number in (1, 2):
        add(db, 2021, number)
    add(db, 2022, 1)
    put(client, admin, 2021, {"status": "RECORDED", "expected_questions": 8})
    put(client, admin, 2022, {"status": "RECORDED", "expected_questions": 1})
    body = trends(client)
    assert [(p["year"], p["questions"], p["expected_questions"]) for p in body["papers"]] == [
        (2021, 2, 8),
        (2022, 1, 1),
    ]
    note = body["limitations"]
    assert "2021: 2 of the paper's 8 questions are recorded." in note
    assert not any(line.startswith("2022:") for line in note)
    assert not any("how many questions" in line for line in note)


def test_an_unavailable_paper_is_named_with_its_reason_not_as_a_gap(client, admin, db) -> None:
    add(db, 2019, 1)
    add(db, 2022, 1)
    put(client, admin, 2020, {"status": "UNAVAILABLE", "reason": "Paper not published."})
    body = trends(client)
    assert body["unavailable"] == [{"year": 2020, "reason": "Paper not published."}]
    assert body["missing_years"] == [2021]
    assert "Paper not available for 2020: Paper not published." in body["limitations"]
    assert body["papers_counted"] == 2  # an unavailable paper is never counted as a paper


def test_multi_topic_questions_are_disclosed(client, signed_in, db) -> None:
    add(db, 2021, 1, (T1, T2))
    add(db, 2021, 2, (T1,))
    body = trends(client)
    assert body["multi_topic_questions"] == 1
    tagged = {i["name"]: i["questions"] for i in body["items"]}
    assert tagged["Topic 1"] == [
        {"year": 2021, "question_no": 1, "topic_count": 2},
        {"year": 2021, "question_no": 2, "topic_count": 1},
    ]
    assert any("1 of the questions counted is tagged" in line for line in body["limitations"])
