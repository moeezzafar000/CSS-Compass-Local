"""A1.17: library search (API-09 `q`) covers note text, and old databases are upgraded safely.

Synthetic data only. MongoDB allows one text index per collection, so the title-only
`title_text` index of earlier versions must be replaced, not joined (decision D26).
"""

import pytest
from bson import ObjectId
from pymongo.errors import OperationFailure

from app.db import indexes
from app.repositories import resources
from tests.factories.learning import OTHER_SUBJECT, SUBJECT, T1, T2, make_subject, make_topic
from tests.test_study_material import API, make_material, make_source, rid


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics", "sources", "bookmarks"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, group="OPTIONAL", order=2)
    make_topic(db, T1)
    make_topic(db, T2, order=2)
    make_source(db)


def _ids(client, **params) -> list[str]:
    response = client.get(f"{API}/materials", params=params)
    assert response.status_code == 200, response.text
    return [item["id"] for item in response.json()["items"]]


def _text_indexes(db) -> dict[str, dict]:
    return {
        name: info
        for name, info in db.resources.index_information().items()
        if ("_fts", "text") in [tuple(k) for k in info["key"]]
    }


# Search -----------------------------------------------------------------------------------


def test_a_word_only_in_the_note_text_is_found(client, signed_in, db) -> None:
    make_material(db, 1, title="Water notes", body_markdown="The reservoir silts up every year.")
    make_material(db, 2, title="Budget notes", body_markdown="Councils keep a reserve fund.")
    assert _ids(client, q="reservoir") == [rid(1)]
    assert _ids(client, q="silting") == [rid(1)]  # English stemming, as for titles
    assert _ids(client, q="nothing-like-this") == []


def test_a_title_match_comes_before_a_text_match(client, signed_in, db) -> None:
    # The text-only match is the most recently changed, so date order alone would put it first.
    make_material(db, 1, title="Rivers", body_markdown="Rain feeds the canal network.")
    make_material(db, 2, title="Canal history", body_markdown="Synthetic note.")
    assert _ids(client, q="canal") == [rid(2), rid(1)]
    assert _ids(client) == [rid(1), rid(2)]  # without a search: newest change first, as before


def test_drafts_withdrawn_and_unpublished_text_never_match(client, signed_in, db) -> None:
    for n, status in enumerate(("DRAFT", "PENDING_REVIEW", "REJECTED", "WITHDRAWN"), start=1):
        make_material(db, n, status=status, body_markdown="A hidden embankment report.")
    make_material(db, 9, body_markdown="A published embankment note.")
    assert _ids(client, q="embankment") == [rid(9)]


def test_text_search_keeps_every_filter(client, signed_in, db) -> None:
    body = "Notes on provincial autonomy."
    make_material(db, 1, body_markdown=body, type="PAPER", year=2022)
    make_material(db, 2, body_markdown=body, subject_id=ObjectId(OTHER_SUBJECT))
    make_material(db, 3, body_markdown=body, topic_ids=[ObjectId(T2)])
    make_material(db, 4, body_markdown="Something else.")
    assert set(_ids(client, q="autonomy")) == {rid(1), rid(2), rid(3)}
    assert _ids(client, q="autonomy", subject_id=OTHER_SUBJECT) == [rid(2)]
    assert _ids(client, q="autonomy", topic_id=T2) == [rid(3)]
    assert _ids(client, q="autonomy", type="PAPER") == [rid(1)]
    assert _ids(client, q="autonomy", year=2022) == [rid(1)]
    assert _ids(client, q="autonomy", subject_id=SUBJECT, type="BOOK") == []


def test_text_search_pages_with_a_true_total_and_no_bodies(client, signed_in, db) -> None:
    for n in range(1, 6):
        make_material(db, n, body_markdown="Monsoon rainfall notes.")
    first = client.get(f"{API}/materials", params={"q": "monsoon", "page_size": 2}).json()
    second = client.get(
        f"{API}/materials", params={"q": "monsoon", "page_size": 2, "page": 2}
    ).json()
    third = client.get(
        f"{API}/materials", params={"q": "monsoon", "page_size": 2, "page": 3}
    ).json()
    assert first["total"] == second["total"] == 5
    seen = [i["id"] for p in (first, second, third) for i in p["items"]]
    assert sorted(seen) == sorted(rid(n) for n in range(1, 6))  # no item lost or repeated
    assert all("body_markdown" not in i for i in first["items"])


def test_text_search_needs_a_session(client) -> None:
    assert client.get(f"{API}/materials", params={"q": "anything"}).status_code == 401


def test_search_while_the_index_is_rebuilt_is_a_retryable_503(client, signed_in, db) -> None:
    make_material(db, 1, body_markdown="Synthetic.")
    db.resources.drop_index(indexes.RESOURCES_TEXT["name"])
    response = client.get(f"{API}/materials", params={"q": "synthetic"})
    assert response.status_code == 503
    error = response.json()["error"]
    assert error["code"] == "DEPENDENCY_UNAVAILABLE" and error["retryable"] is True
    assert client.get(f"{API}/materials").status_code == 200  # browsing still works


# Upgrading a database that has the old title-only index ------------------------------------


def _old_database(db) -> None:
    db.drop_collection("resources")
    db.resources.create_index([("title", "text")])  # what every earlier version created
    make_material(db, 1, title="Water notes", body_markdown="The reservoir silts up.")


def test_old_title_index_clashes_with_the_new_one_without_the_upgrade(db) -> None:
    _old_database(db)
    with pytest.raises(OperationFailure) as caught:
        db.resources.create_index(indexes.RESOURCES_TEXT_KEYS, **indexes.RESOURCES_TEXT)
    assert caught.value.code == 85  # IndexOptionsConflict: the problem A1.15 found


def test_start_up_replaces_the_old_title_index(client, signed_in, db) -> None:
    _old_database(db)
    assert set(_text_indexes(db)) == {"title_text"}
    assert _ids(client, q="reservoir") == []  # old index: titles only
    indexes.ensure_all(db)
    text = _text_indexes(db)
    assert set(text) == {"resources_text_v3"}
    assert text["resources_text_v3"]["weights"] == {"title": 10, "body_markdown": 1, "file_text": 1}
    assert _ids(client, q="reservoir") == [rid(1)]
    assert db.resources.count_documents({}) == 1  # data untouched
    indexes.ensure_all(db)  # again: nothing to do, nothing fails
    assert set(_text_indexes(db)) == {"resources_text_v3"}


def test_the_repository_safety_net_upgrades_too(db) -> None:
    _old_database(db)
    resources.ensure_indexes.cache_clear()
    resources.insert({"type": "NOTE", "title": "New", "status": "DRAFT"})  # runs ensure_indexes
    assert set(_text_indexes(db)) == {"resources_text_v3"}


class _StaleCollection:
    """Lists an index that another process has already dropped."""

    def __init__(self, code: int) -> None:
        self.code = code

    def index_information(self) -> dict:
        return {
            "_id_": {"key": [("_id", 1)]},
            "title_text": {"key": [("_fts", "text"), ("_ftsx", 1)]},
            "resources_text_v2": {"key": [("_fts", "text"), ("_ftsx", 1)]},
        }

    def drop_index(self, name: str) -> None:
        raise OperationFailure("gone", code=self.code)


def test_two_processes_upgrading_at_once_do_not_fail() -> None:
    dropped = indexes.drop_other_text_indexes(_StaleCollection(27), "resources_text_v2")
    assert dropped == ["title_text"]  # IndexNotFound: the other process won, which is fine


def test_any_other_drop_failure_is_not_hidden() -> None:
    with pytest.raises(OperationFailure):
        indexes.drop_other_text_indexes(_StaleCollection(13), "resources_text_v2")


def test_other_indexes_are_never_dropped(db) -> None:
    _old_database(db)
    indexes.ensure_all(db)
    names = set(db.resources.index_information())
    assert {"status_1_subject_id_1_type_1", "topic_ids_1_status_1", "_id_"} <= names
