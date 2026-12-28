"""A1.5 / M02 FR-007 and M06 FR-031: past-paper material keeps its year, and the subject, year
and topic filters give exactly the matching published papers. Synthetic data only."""

import pytest
from bson import ObjectId

from tests.content_samples import MATERIALS, TOPIC, material
from tests.factories.learning import OTHER_SUBJECT, SUBJECT, T1, T2, T3, make_subject, make_topic
from tests.test_study_material import make_material, make_source, rid

API = "/api/v1"
SOURCE = "e" * 24  # the source make_source() stores; approval needs it to exist
REVIEW = "/api/v1/admin/content/resource/{id}/review"


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics", "sources", "bookmarks"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)
    make_topic(db, T1)
    make_topic(db, T2, order=2)
    make_topic(db, T3, OTHER_SUBJECT, order=3)
    make_source(db)


def paper(**fields) -> dict:
    fields = {"year": 2021, **fields}
    return material(
        type="PAPER", title="Synthetic paper", subject_id=SUBJECT, source_id=SOURCE, **fields
    )


def decide(client, headers, resource_id, decision, revision) -> None:
    body = {"decision": decision, "expected_revision": revision}
    if decision == "REJECT":
        body["reason"] = "Synthetic reason for the test."
    response = client.post(REVIEW.format(id=resource_id), json=body, headers=headers)
    assert response.status_code == 200, response.text


# ---- validation -----------------------------------------------------------------------------


def test_a_paper_must_have_a_year(client, admin, db) -> None:
    response = client.post(MATERIALS, json=paper(year=None), headers=admin)
    assert response.status_code == 422
    assert "year" in [f["path"] for f in response.json()["error"]["fields"]]
    body = paper()
    del body["year"]
    assert client.post(MATERIALS, json=body, headers=admin).status_code == 422
    assert db.resources.count_documents({}) == 0


@pytest.mark.parametrize("year", [1949, 2101, "twenty", 2021.5])
def test_a_paper_year_must_be_a_real_year(client, admin, year) -> None:
    assert client.post(MATERIALS, json=paper(year=year), headers=admin).status_code == 422


def test_other_material_may_still_leave_the_year_out(client, admin) -> None:
    assert client.post(MATERIALS, json=material(), headers=admin).status_code == 201


def test_editing_cannot_clear_a_papers_year(client, admin, db) -> None:
    created = client.post(MATERIALS, json=paper(), headers=admin).json()
    response = client.patch(
        f"{MATERIALS}/{created['id']}",
        json={"expected_revision": 1, "year": None},
        headers=admin,
    )
    assert response.status_code == 422
    assert db.resources.find_one({"_id": ObjectId(created["id"])})["year"] == 2021


# ---- the year survives edit, save, reopen and publish ------------------------------------


def test_year_subject_and_topics_survive_edit_review_and_publication(client, admin, db) -> None:
    created = client.post(MATERIALS, json=paper(), headers=admin).json()
    resource_id = created["id"]
    for revision, title in enumerate(("Edit one", "Edit two", "Edit three"), start=1):
        response = client.patch(
            f"{MATERIALS}/{resource_id}",
            json={"expected_revision": revision, "title": title},
            headers=admin,
        )
        assert response.status_code == 200, response.text
        reopened = client.get(f"{MATERIALS}/{resource_id}").json()
        assert (reopened["year"], reopened["subject_id"], reopened["topic_ids"]) == (
            2021,
            SUBJECT,
            [TOPIC],
        )
    revision = client.get(f"{MATERIALS}/{resource_id}").json()["revision"]
    decide(client, admin, resource_id, "SUBMIT", revision)
    decide(client, admin, resource_id, "APPROVE", revision + 1)
    document = db.resources.find_one({"_id": ObjectId(resource_id)})
    assert (document["status"], document["year"], document["title"]) == (
        "PUBLISHED",
        2021,
        "Edit three",
    )


def test_a_rejected_paper_edited_and_resubmitted_keeps_its_year(client, admin, db) -> None:
    resource_id = client.post(MATERIALS, json=paper(), headers=admin).json()["id"]
    decide(client, admin, resource_id, "SUBMIT", 1)
    decide(client, admin, resource_id, "REJECT", 2)
    response = client.patch(
        f"{MATERIALS}/{resource_id}",
        json={"expected_revision": 3, "title": "Fixed"},
        headers=admin,
    )
    assert response.status_code == 200
    assert db.resources.find_one({"_id": ObjectId(resource_id)})["year"] == 2021


# ---- filters ------------------------------------------------------------------------------


@pytest.fixture
def library(db) -> None:
    make_material(db, 1, type="PAPER", year=2021, title="PA 2021 topic 1")
    make_material(db, 2, type="PAPER", year=2022, title="PA 2022 topic 1")
    make_material(db, 3, type="PAPER", year=2022, title="PA 2022 topic 2", topic_ids=[ObjectId(T2)])
    make_material(
        db,
        4,
        type="PAPER",
        year=2022,
        title="Other 2022",
        subject_id=ObjectId(OTHER_SUBJECT),
        topic_ids=[ObjectId(T3)],
    )
    make_material(db, 5, type="NOTE", year=2022, title="A note from 2022")
    make_material(db, 6, type="PAPER", year=2022, title="Draft paper", status="DRAFT")
    make_material(db, 7, type="PAPER", year=2022, title="Withdrawn paper", status="WITHDRAWN")
    make_material(db, 8, type="PAPER", year=None, title="Paper with no year")


def papers(client, **params) -> set[str]:
    response = client.get(f"{API}/materials", params={"type": "PAPER", **params})
    assert response.status_code == 200, response.text
    return {item["id"] for item in response.json()["items"]}


def test_subject_filter(client, signed_in, library) -> None:
    assert papers(client, subject_id=SUBJECT) == {rid(1), rid(2), rid(3), rid(8)}
    assert papers(client, subject_id=OTHER_SUBJECT) == {rid(4)}


def test_year_filter(client, signed_in, library) -> None:
    assert papers(client, year=2021) == {rid(1)}
    assert papers(client, year=2022) == {rid(2), rid(3), rid(4)}


def test_topic_filter(client, signed_in, library) -> None:
    assert papers(client, topic_id=T1) == {rid(1), rid(2), rid(8)}
    assert papers(client, topic_id=T2) == {rid(3)}


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"subject_id": SUBJECT, "year": 2022}, {2, 3}),
        ({"subject_id": SUBJECT, "year": 2022, "topic_id": T1}, {2}),
        ({"subject_id": SUBJECT, "year": 2022, "topic_id": T2}, {3}),
        ({"subject_id": SUBJECT, "topic_id": T2}, {3}),
        ({"year": 2022, "topic_id": T3}, {4}),
        ({"subject_id": OTHER_SUBJECT, "year": 2022, "topic_id": T3}, {4}),
    ],
)
def test_filters_combine_with_and(client, signed_in, library, params, expected) -> None:
    assert papers(client, **params) == {rid(n) for n in expected}


@pytest.mark.parametrize(
    "params",
    [
        {"year": 2016},
        {"subject_id": OTHER_SUBJECT, "year": 2021},
        {"subject_id": OTHER_SUBJECT, "topic_id": T1},
        {"subject_id": SUBJECT, "year": 2021, "topic_id": T2},
        {"subject_id": "9" * 24},
        {"topic_id": "9" * 24},
    ],
)
def test_a_filter_with_no_match_is_an_empty_page_not_an_error(
    client, signed_in, library, params
) -> None:
    response = client.get(f"{API}/materials", params={"type": "PAPER", **params})
    assert response.status_code == 200
    assert response.json()["items"] == [] and response.json()["total"] == 0


def test_drafts_and_withdrawn_papers_never_appear(client, signed_in, library) -> None:
    everything = papers(client)
    assert rid(6) not in everything and rid(7) not in everything


def test_a_paper_without_a_year_is_found_only_without_the_year_filter(
    client, signed_in, library
) -> None:
    assert rid(8) in papers(client)
    assert rid(8) not in papers(client, year=2022)
