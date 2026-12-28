"""A1.5 / M06 FR-031: a past-paper question keeps its year, number and tags on every revision.

Synthetic data only. The audit (A0) found that editing a past-paper question (API-46) wrote the
next version without its `past_paper` block, so the question dropped out of the topic trends.
"""

import pytest
from bson import ObjectId
from fastapi.testclient import TestClient

from app.main import app
from tests.conftest import ORIGIN, PASSWORD
from tests.content_samples import QUESTIONS, RUBRIC, rubric_record, written
from tests.factories.learning import OTHER_SUBJECT, SUBJECT, T1, T2, T3, make_subject, make_topic

SOURCE = "e" * 24
OTHER_SOURCE = "e" * 23 + "f"
TRENDS = "/api/v1/topics/trends"
REVIEW = "/api/v1/admin/content/question/{id}/review"


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics", "sources"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)
    make_topic(db, T1, SUBJECT, order=1)
    make_topic(db, T2, SUBJECT, order=2)
    make_topic(db, T3, OTHER_SUBJECT, order=3)
    for source in (SOURCE, OTHER_SOURCE):
        db.sources.insert_one({"_id": ObjectId(source), "title": "Synthetic paper"})
    db.drop_collection("rubric_versions")
    rubric_record(db, "DESCRIPTIVE", SUBJECT)  # D55: publishing needs a real, matching rubric


def short(year: int | None = 2021, number: int = 1, **fields) -> dict:
    """A past-paper SHORT question body. Pass year=None to leave the block out."""
    body = written("SHORT", subject_id=SUBJECT, topic_ids=[T1], source_id=SOURCE, max_mark=2)
    del body["rubric_version_id"]
    body["key"] = {"accepted_answers": ["1947"]}
    if year is not None:
        body["past_paper"] = {"year": year, "question_no": number}
    return {**body, **fields}


def descriptive(year: int = 2021, number: int = 1, **fields) -> dict:
    body = written("DESCRIPTIVE", subject_id=SUBJECT, topic_ids=[T1], source_id=SOURCE)
    body["past_paper"] = {"year": year, "question_no": number}
    return {**body, **fields}


def create(client, headers, body) -> str:
    response = client.post(QUESTIONS, json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def revise(client, headers, version_id, revision=1, **changes):
    body = {"expected_revision": revision, **changes}
    return client.patch(f"{QUESTIONS}/{version_id}", json=body, headers=headers)


def decide(client, headers, version_id, decision, revision):
    body = {"decision": decision, "expected_revision": revision}
    response = client.post(REVIEW.format(id=version_id), json=body, headers=headers)
    assert response.status_code == 200, response.text


def publish(client, headers, version_id) -> None:
    decide(client, headers, version_id, "SUBMIT", 1)
    decide(client, headers, version_id, "APPROVE", 2)


def stored(db, version_id) -> dict:
    return db.question_versions.find_one({"_id": ObjectId(version_id)})


def issue_paths(response) -> list[str]:
    return [f["path"] for f in response.json()["error"]["fields"]]


def seeded(db, n: int, year: int | None = 2021, topic: str = T1, **fields) -> ObjectId:
    """A PUBLISHED past-paper question written the way the import script writes it."""
    document = {
        "_id": ObjectId(f"f{n:023x}"),
        "question_id": ObjectId(f"d{n:023x}"),
        "version": 1,
        "type": "SHORT",
        "prompt": f"Synthetic past question {n}?",
        "subject_id": ObjectId(SUBJECT),
        "topic_ids": [ObjectId(topic)],
        "source_id": ObjectId(SOURCE),
        "options": None,
        "key": {"accepted_answers": ["1947"]},
        "rubric_version_id": None,
        "max_mark": 2.0,
        "word_limit": None,
        "assessment_mode": "OBJECTIVE",
        "generated": False,
        "status": "PUBLISHED",
        "revision": 3,
        **fields,
    }
    if year is not None:
        document["past_paper"] = {"year": year, "question_no": n}
    db.question_versions.insert_one(document)
    return document["_id"]


@pytest.fixture
def student(db) -> tuple[TestClient, dict[str, str]]:
    """A second client, signed in as a student, so an admin session can run beside it."""
    client = TestClient(app, headers={"Origin": ORIGIN})
    credentials = {"email": "reader@example.test", "password": PASSWORD}
    assert (
        client.post("/api/v1/auth/register", json={**credentials, "name": "Reader"}).status_code
        == 201
    )
    response = client.post("/api/v1/auth/login", json=credentials)
    return client, {"X-CSRF-Token": response.json()["csrf_token"]}


def trends(student, **params) -> dict:
    client, _ = student
    response = client.get(TRENDS, params={"subject_id": SUBJECT, **params})
    assert response.status_code == 200, response.text
    return response.json()


# ---- the audited defect -------------------------------------------------------------------


def test_editing_an_imported_question_keeps_its_year_and_number(client, admin, db) -> None:
    first = seeded(db, 7, year=2022)
    response = revise(client, admin, str(first), revision=3, prompt="Reworded question?")
    assert response.status_code == 200, response.text
    new = stored(db, response.json()["id"])
    assert new["past_paper"] == {"year": 2022, "question_no": 7}
    assert stored(db, first)["past_paper"] == {"year": 2022, "question_no": 7}


def test_audit_case_four_questions_stay_four_after_one_is_edited(
    client, admin, db, student
) -> None:
    ids = [seeded(db, n, year=2020 + n) for n in range(1, 5)]
    assert trends(student)["questions_counted"] == 4
    new_id = revise(client, admin, str(ids[0]), revision=3, prompt="Edited?").json()["id"]
    publish(client, admin, new_id)
    after = trends(student)
    assert after["questions_counted"] == 4
    assert after["paper_years"] == [2021, 2022, 2023, 2024]
    # The old version was withdrawn but is kept as history.
    assert stored(db, ids[0])["status"] == "WITHDRAWN"


def test_year_survives_many_revisions_and_every_republish(client, admin, db, student) -> None:
    version = create(client, admin, short(year=2019, number=4))
    publish(client, admin, version)
    chain = [version]
    for round_number in range(1, 5):
        response = revise(
            client,
            admin,
            chain[-1],
            revision=3,
            prompt=f"Edit {round_number}?",
        )
        assert response.status_code == 200, response.text
        chain.append(response.json()["id"])
        publish(client, admin, chain[-1])
    assert [stored(db, v)["past_paper"] for v in chain] == [{"year": 2019, "question_no": 4}] * 5
    assert [stored(db, v)["status"] for v in chain] == ["WITHDRAWN"] * 4 + ["PUBLISHED"]
    body = trends(student)
    assert body["questions_counted"] == 1 and body["paper_years"] == [2019]


def test_save_and_reopen_shows_the_same_metadata(client, admin) -> None:
    version = create(client, admin, short(year=2018, number=3))
    reopened = client.get(f"{QUESTIONS}/{version}").json()
    assert reopened["past_paper"] == {"year": 2018, "question_no": 3}
    revised = revise(client, admin, version, prompt="Again?").json()["id"]
    assert client.get(f"{QUESTIONS}/{revised}").json()["past_paper"] == {
        "year": 2018,
        "question_no": 3,
    }
    listed = client.get(QUESTIONS).json()["items"]
    assert {i["id"]: i["past_paper"] for i in listed}[revised] == {"year": 2018, "question_no": 3}


# ---- everything else the record carries ---------------------------------------------------


@pytest.mark.parametrize("make", [short, descriptive], ids=["short", "descriptive"])
def test_revision_keeps_every_metadata_field(client, admin, db, make) -> None:
    first = create(client, admin, make(year=2017, number=5, topic_ids=[T1, T2], max_mark=15))
    before = stored(db, first)
    new = stored(db, revise(client, admin, first, prompt="Only the wording changes?").json()["id"])
    for name in (
        "type",
        "subject_id",
        "topic_ids",
        "source_id",
        "max_mark",
        "rubric_version_id",
        "key",
        "word_limit",
        "past_paper",
        "assessment_mode",
    ):
        assert new[name] == before[name], name
    assert new["question_id"] == before["question_id"]


def test_rubric_association_survives_republishing(client, admin, db) -> None:
    first = create(client, admin, descriptive(year=2016, number=2))
    publish(client, admin, first)
    second = revise(client, admin, first, revision=3, prompt="Better?").json()["id"]
    publish(client, admin, second)
    assert stored(db, second)["rubric_version_id"] == ObjectId(RUBRIC)
    assert stored(db, first)["rubric_version_id"] == ObjectId(RUBRIC)


def test_a_question_without_a_past_paper_gets_no_empty_block(client, admin, db, student) -> None:
    version = create(client, admin, short(year=None))
    assert "past_paper" not in stored(db, version)
    assert client.get(f"{QUESTIONS}/{version}").json()["past_paper"] is None
    revised = revise(client, admin, version, prompt="Still ordinary?").json()["id"]
    assert "past_paper" not in stored(db, revised)
    publish(client, admin, revised)
    # A stored null would crash the trends read; an ordinary question is simply not counted.
    assert trends(student)["questions_counted"] == 0


def test_year_and_number_can_be_corrected_in_a_new_version(client, admin, db) -> None:
    first = create(client, admin, short(year=2010, number=1))
    response = revise(client, admin, first, past_paper={"year": 2011, "question_no": 6})
    assert response.status_code == 200, response.text
    assert stored(db, response.json()["id"])["past_paper"] == {"year": 2011, "question_no": 6}
    assert stored(db, first)["past_paper"] == {"year": 2010, "question_no": 1}


# ---- invalid and missing metadata ---------------------------------------------------------

BAD_BLOCKS = [
    ({"question_no": 1}, "year"),
    ({"year": 2021}, "question_no"),
    ({"year": 1949, "question_no": 1}, "year"),
    ({"year": 2101, "question_no": 1}, "year"),
    ({"year": "2021", "question_no": 1}, "year"),
    ({"year": 2021.5, "question_no": 1}, "year"),
    ({"year": None, "question_no": 1}, "year"),
    ({"year": 2021, "question_no": 0}, "question_no"),
    ({"year": 2021, "question_no": -1}, "question_no"),
    ({"year": 2021, "question_no": 100}, "question_no"),
    ({"year": 2021, "question_no": "one"}, "question_no"),
    ({"year": 2021, "question_no": 1, "paper": "A"}, "paper"),
    ({}, "year"),
]


@pytest.mark.parametrize(("block", "field"), BAD_BLOCKS)
def test_create_refuses_invalid_past_paper_metadata(client, admin, db, block, field) -> None:
    response = client.post(QUESTIONS, json=short(past_paper=block), headers=admin)
    assert response.status_code == 422, response.text
    assert any(path.endswith(f"past_paper.{field}") for path in issue_paths(response))
    assert db.question_versions.count_documents({}) == 0


@pytest.mark.parametrize(("block", "field"), BAD_BLOCKS)
def test_revision_refuses_invalid_past_paper_metadata(client, admin, db, block, field) -> None:
    first = create(client, admin, short())
    response = revise(client, admin, first, past_paper=block)
    assert response.status_code == 422, response.text
    assert any(path.endswith(f"past_paper.{field}") for path in issue_paths(response))
    assert db.question_versions.count_documents({}) == 1


def test_a_revision_cannot_remove_the_past_paper_block(client, admin, db) -> None:
    first = create(client, admin, short())
    response = revise(client, admin, first, past_paper=None)
    assert response.status_code == 422
    assert "past_paper" in issue_paths(response)
    assert db.question_versions.count_documents({}) == 1


def test_a_past_paper_question_must_name_real_catalogue_records(client, admin, db) -> None:
    unknown = "9" * 24
    cases = {
        "subject_id": short(subject_id=unknown, topic_ids=[T1]),
        "topic_ids": short(topic_ids=[unknown]),
        "source_id": short(source_id=unknown),
    }
    for path, body in cases.items():
        response = client.post(QUESTIONS, json=body, headers=admin)
        assert response.status_code == 422, path
        assert path in issue_paths(response), path
    assert db.question_versions.count_documents({}) == 0


def test_a_topic_must_belong_to_the_questions_subject(client, admin) -> None:
    response = client.post(QUESTIONS, json=short(topic_ids=[T1, T3]), headers=admin)
    assert response.status_code == 422
    assert "topic_ids" in issue_paths(response)


def test_a_revision_is_checked_against_the_catalogue_too(client, admin, db) -> None:
    first = create(client, admin, short())
    response = revise(client, admin, first, topic_ids=[T3])
    assert response.status_code == 422
    assert db.question_versions.count_documents({}) == 1


# ---- duplicates ---------------------------------------------------------------------------


def test_two_questions_cannot_share_a_paper_and_number(client, admin, db) -> None:
    create(client, admin, short(year=2021, number=2))
    response = client.post(QUESTIONS, json=short(year=2021, number=2), headers=admin)
    assert response.status_code == 409, response.text
    assert response.json()["error"]["code"] == "DUPLICATE_PAST_PAPER_QUESTION"
    assert db.question_versions.count_documents({}) == 1


def test_a_revision_cannot_move_onto_another_questions_number(client, admin, db) -> None:
    create(client, admin, short(year=2021, number=1))
    second = create(client, admin, short(year=2021, number=2))
    response = revise(client, admin, second, past_paper={"year": 2021, "question_no": 1})
    assert response.status_code == 409
    assert db.question_versions.count_documents({}) == 2


def test_new_versions_of_the_same_question_are_not_duplicates(client, admin) -> None:
    first = create(client, admin, short(year=2021, number=2))
    publish(client, admin, first)
    assert revise(client, admin, first, revision=3, prompt="v2?").status_code == 200


def test_same_number_in_another_year_or_subject_is_fine(client, admin, db) -> None:
    create(client, admin, short(year=2021, number=2))
    create(client, admin, short(year=2022, number=2))
    other = short(year=2021, number=2, subject_id=OTHER_SUBJECT, topic_ids=[T3])
    create(client, admin, other)
    assert db.question_versions.count_documents({}) == 3


@pytest.mark.parametrize("status", ["WITHDRAWN", "REJECTED"])
def test_a_withdrawn_or_rejected_question_frees_its_number(client, admin, db, status) -> None:
    first = create(client, admin, short(year=2021, number=2))
    db.question_versions.update_one({"_id": ObjectId(first)}, {"$set": {"status": status}})
    create(client, admin, short(year=2021, number=2))


def test_a_question_without_a_paper_never_collides(client, admin) -> None:
    create(client, admin, short(year=None))
    create(client, admin, short(year=None))


# ---- who may do it ------------------------------------------------------------------------


def test_only_an_admin_can_create_or_revise_past_paper_questions(
    client, admin, db, student
) -> None:
    version = create(client, admin, short())
    other, csrf = student
    assert other.post(QUESTIONS, json=short(number=9), headers=csrf).status_code == 403
    patch = {"expected_revision": 1, "past_paper": {"year": 2000, "question_no": 1}}
    assert other.patch(f"{QUESTIONS}/{version}", json=patch, headers=csrf).status_code == 403
    assert other.get(f"{QUESTIONS}/{version}").status_code == 403
    assert db.question_versions.count_documents({}) == 1


def test_visitors_are_refused(db) -> None:
    visitor = TestClient(app, headers={"Origin": ORIGIN})
    assert visitor.post(QUESTIONS, json=short()).status_code == 401
    assert visitor.get(TRENDS, params={"subject_id": SUBJECT}).status_code == 401


# ---- history --------------------------------------------------------------------------------


def test_an_attempt_keeps_its_snapshot_when_the_question_is_edited(
    client, admin, db, student
) -> None:
    other, csrf = student
    first = seeded(db, 3, year=2020)
    started = other.post(
        "/api/v1/attempts",
        json={"mode": "QUESTION_BANK", "subject_id": SUBJECT, "question_count": 1},
        headers=csrf,
    )
    assert started.status_code == 201, started.text
    attempt = db.attempts.find_one({"_id": ObjectId(started.json()["id"])})
    snapshot = attempt["snapshots"][0]
    assert snapshot["version"] == 1

    new_id = revise(
        client,
        admin,
        str(first),
        revision=3,
        prompt="Reworded?",
        past_paper={"year": 2021, "question_no": 3},
    ).json()["id"]
    publish(client, admin, new_id)

    after = db.attempts.find_one({"_id": attempt["_id"]})
    assert after["snapshots"] == attempt["snapshots"]
    assert after["snapshots"][0]["prompt"] == "Synthetic past question 3?"
    old = stored(db, first)
    assert (old["status"], old["prompt"], old["past_paper"]["year"]) == (
        "WITHDRAWN",
        "Synthetic past question 3?",
        2020,
    )
    assert stored(db, new_id)["past_paper"]["year"] == 2021


# ---- what the import and the API do not accept yet -----------------------------------------


def test_a_tag_only_past_paper_question_is_not_supported_yet(client, admin, db) -> None:
    """Documented gap (docs/proposals/SP-01): a written question needs a rubric version, so a
    record that only carries year, number and topic tags cannot be stored. This test pins the
    current behaviour; change it together with an approved schema change, not before."""
    body = descriptive()
    del body["rubric_version_id"]
    response = client.post(QUESTIONS, json=body, headers=admin)
    assert response.status_code == 422
    assert any(path.endswith("rubric_version_id") for path in issue_paths(response))
    assert db.question_versions.count_documents({}) == 0
