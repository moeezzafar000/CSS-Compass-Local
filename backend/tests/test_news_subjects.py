"""M07: news items are linked to CSS subjects through their categories (decision D46)."""

import pytest
from bson import ObjectId

from app.services import news_subjects
from tests.factories.learning import make_subject
from tests.test_news import ADMIN, LIST, _clean, manual, publish  # noqa: F401

SUBJECTS = {"PA": "a1", "CA": "a2", "GSA": "a3"}


@pytest.fixture(autouse=True)
def _subjects(db) -> None:
    db.drop_collection("subjects")
    for order, (code, tail) in enumerate(SUBJECTS.items(), start=1):
        make_subject(db, "c" * 22 + tail, order=order)
        db.subjects.update_one({"_id": ObjectId("c" * 22 + tail)}, {"$set": {"code": code}})


def add(client, admin, n: int, categories: list[str]) -> None:
    body = manual(
        title=f"Item number {n}", source_url=f"https://news.example.test/{n}", categories=categories
    )
    created = client.post(ADMIN, json=body, headers=admin)
    assert created.status_code == 201, created.text
    publish(client, admin, created.json()["id"])


def test_the_table_is_exact() -> None:
    assert news_subjects.subject_codes(["PAKISTAN"]) == ["PA", "CA"]
    assert news_subjects.subject_codes(["SCIENCE_TECH", "PAKISTAN"]) == ["GSA", "CA", "PA"]
    assert news_subjects.categories_for("GSA") == ["ENVIRONMENT", "SCIENCE_TECH"]
    assert news_subjects.categories_for("ISL") == []


def test_a_card_names_its_subjects(client, admin) -> None:
    add(client, admin, 1, ["ENVIRONMENT"])
    [item] = client.get(LIST).json()["items"]
    assert [s["code"] for s in item["subjects"]] == ["CA", "GSA"]
    assert item["subjects"][0]["id"] == str(ObjectId("c" * 22 + "a2"))


def test_filter_by_subject(client, admin) -> None:
    add(client, admin, 1, ["PAKISTAN"])
    add(client, admin, 2, ["SCIENCE_TECH"])
    add(client, admin, 3, ["ECONOMY"])

    def titles(**params) -> set[str]:
        body = client.get(LIST, params=params).json()
        return {i["title"] for i in body["items"]}

    pa, ca, gsa = (str(ObjectId("c" * 22 + t)) for t in ("a1", "a2", "a3"))
    assert titles(subject_id=pa) == {"Item number 1"}
    assert titles(subject_id=gsa) == {"Item number 2"}
    assert titles(subject_id=ca) == {"Item number 1", "Item number 2", "Item number 3"}
    assert titles(subject_id=ca, category="ECONOMY") == {"Item number 3"}
    assert titles(subject_id=pa, category="ECONOMY") == set()
    assert titles(subject_id="9" * 24) == set()
    assert client.get(LIST, params={"subject_id": "nope"}).status_code == 422


def test_a_subject_missing_from_the_catalogue_is_just_left_out(client, admin, db) -> None:
    add(client, admin, 1, ["PAKISTAN"])
    db.subjects.delete_one({"code": "PA"})
    [item] = client.get(LIST).json()["items"]
    assert [s["code"] for s in item["subjects"]] == ["CA"]
