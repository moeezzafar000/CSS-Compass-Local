"""M02: API-07 to API-13 and API-39. Synthetic data, inserted straight into the test database."""

from datetime import timedelta

import pytest
from bson import ObjectId

from app.services.clock import utc_now
from tests.factories.learning import OTHER_SUBJECT, SUBJECT, T1, T2, make_subject, make_topic

API = "/api/v1"
NOW = utc_now()
SOURCE = ObjectId("e" * 24)
PDF = b"%PDF-1.4 synthetic"


def rid(n: int) -> str:
    return f"f{n:023x}"


def make_source(db, basis: str | None = "Team-written, free to share") -> None:
    db.sources.replace_one(
        {"_id": SOURCE},
        {
            "_id": SOURCE,
            "publisher": "CSS Compass AI team",
            "title": "Team notes",
            "url": None,
            "access_date": NOW,
            "permission_basis": basis,
            "source_kind": "TEAM_AUTHORED",
        },
        upsert=True,
    )


def make_material(db, n: int = 1, **fields) -> str:
    document = {
        "_id": ObjectId(rid(n)),
        "type": "NOTE",
        "title": f"Constitution notes {n}",
        "subject_id": ObjectId(SUBJECT),
        "topic_ids": [ObjectId(T1)],
        "year": None,
        "source_id": SOURCE,
        "file_key": None,
        "body_markdown": "# Notes\nSynthetic.",
        "status": "PUBLISHED",
        "revision": 3,
        "published_at": NOW,
        "updated_at": NOW - timedelta(minutes=n),
        **fields,
    }
    db.resources.insert_one(document)
    return str(document["_id"])


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics", "sources", "bookmarks"):
        db.drop_collection(name)
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, group="OPTIONAL", order=2)
    make_topic(db, T1)
    make_topic(db, T2, order=2)
    make_source(db)


def test_every_route_needs_a_session(client) -> None:
    for url in ("/subjects", "/topics", "/materials", f"/materials/{rid(1)}", "/me/bookmarks"):
        assert client.get(API + url).status_code == 401, url
    assert client.get(f"{API}/materials/{rid(1)}/file").status_code == 401
    assert client.put(f"{API}/me/bookmarks/{rid(1)}").status_code == 401


def test_subjects_in_order_and_filtered_by_group(client, signed_in) -> None:
    items = client.get(f"{API}/subjects").json()["items"]
    assert [i["code"] for i in items] == ["S1", "S2"]
    assert items[0]["available_content_count"] == 0
    only = client.get(f"{API}/subjects", params={"group": "OPTIONAL"}).json()["items"]
    assert [i["group"] for i in only] == ["OPTIONAL"]
    assert client.get(f"{API}/subjects", params={"group": "NOPE"}).status_code == 422
    assert client.get(f"{API}/subjects", params={"bogus": 1}).status_code == 422


def test_topics_filtered_by_subject_and_parent(client, signed_in, db) -> None:
    db.topics.update_one({"_id": ObjectId(T2)}, {"$set": {"parent_id": ObjectId(T1)}})
    everything = client.get(f"{API}/topics").json()["items"]
    assert [t["id"] for t in everything] == [T1, T2]
    assert everything[1]["parent_id"] == T1 and everything[0]["parent_id"] is None
    by_parent = client.get(f"{API}/topics", params={"parent_id": T1}).json()["items"]
    assert [t["id"] for t in by_parent] == [T2]
    assert client.get(f"{API}/topics", params={"subject_id": OTHER_SUBJECT}).json()["items"] == []
    assert client.get(f"{API}/topics", params={"subject_id": "nope"}).status_code == 422


def test_search_returns_only_published_with_source_and_no_secrets(client, signed_in, db) -> None:
    make_material(db, 1, file_key="a" * 32)
    for n, status in enumerate(("DRAFT", "PENDING_REVIEW", "REJECTED", "WITHDRAWN"), start=2):
        make_material(db, n, status=status)
    body = client.get(f"{API}/materials").json()
    assert body["total"] == 1 and body["page"] == 1 and body["page_size"] == 20
    card = body["items"][0]
    assert card["source"]["publisher"] == "CSS Compass AI team"
    assert card["source"]["source_kind"] == "TEAM_AUTHORED"
    assert card["has_file"] is True and card["bookmarked"] is False
    assert "file_key" not in card and "body_markdown" not in card


def test_search_filters_and_text(client, signed_in, db) -> None:
    make_material(db, 1, title="Federalism explained", year=2022, type="PAPER")
    make_material(db, 2, title="Foreign policy", subject_id=ObjectId(OTHER_SUBJECT))
    make_material(db, 3, title="Federal budget", topic_ids=[ObjectId(T2)])

    def ids(**params) -> set[str]:
        response = client.get(f"{API}/materials", params=params)
        assert response.status_code == 200
        return {item["id"] for item in response.json()["items"]}

    assert ids(subject_id=OTHER_SUBJECT) == {rid(2)}
    assert ids(topic_id=T2) == {rid(3)}
    assert ids(type="PAPER") == {rid(1)}
    assert ids(year=2022) == {rid(1)}
    assert ids(q="budget") == {rid(3)}
    assert ids(q="foreign", subject_id=SUBJECT) == set()


def test_search_pages_and_validates(client, signed_in, db) -> None:
    for n in range(1, 4):
        make_material(db, n)
    first = client.get(f"{API}/materials", params={"page_size": 2}).json()
    second = client.get(f"{API}/materials", params={"page_size": 2, "page": 2}).json()
    assert [first["total"], len(first["items"]), len(second["items"])] == [3, 2, 1]
    assert {i["id"] for i in first["items"]}.isdisjoint(i["id"] for i in second["items"])
    for bad in ({"page_size": 51}, {"page": 0}, {"type": "X"}, {"year": 1800}, {"q": ""}):
        assert client.get(f"{API}/materials", params=bad).status_code == 422, bad


def test_read_one_material(client, signed_in, db) -> None:
    make_material(db, 1, file_key="a" * 32)
    body = client.get(f"{API}/materials/{rid(1)}").json()
    assert body["body_markdown"].startswith("# Notes")
    assert body["revision"] == 3 and body["published_at"]
    assert body["subject_name"] == "Subject 1" and body["topic_names"] == ["Topic 1"]
    assert body["downloadable"] is True
    assert "file_key" not in body


@pytest.mark.parametrize("status", ["DRAFT", "PENDING_REVIEW", "REJECTED", "WITHDRAWN"])
def test_unpublished_material_is_404_everywhere(client, signed_in, db, status) -> None:
    make_material(db, 1, status=status, file_key="a" * 32)
    for method, url in (
        ("get", f"/materials/{rid(1)}"),
        ("get", f"/materials/{rid(1)}/file"),
        ("put", f"/me/bookmarks/{rid(1)}"),
    ):
        response = getattr(client, method)(API + url, headers=signed_in)
        assert response.status_code == 404, (method, url)


def test_read_unknown_or_malformed_id_is_404(client, signed_in) -> None:
    assert client.get(f"{API}/materials/{rid(9)}").status_code == 404
    assert client.get(f"{API}/materials/not-an-id").status_code == 404


def store(storage_dir, key: str) -> None:
    storage_dir.mkdir(parents=True, exist_ok=True)
    (storage_dir / f"{key}.pdf").write_bytes(PDF)


def test_file_download_is_an_attachment(client, signed_in, db, storage_dir) -> None:
    key = "b" * 32
    store(storage_dir, key)
    make_material(db, 1, file_key=key, title="Past paper 2022!")
    response = client.get(f"{API}/materials/{rid(1)}/file")
    assert response.status_code == 200
    assert response.content == PDF
    assert response.headers["content-type"] == "application/pdf"
    assert response.headers["content-disposition"].startswith("attachment")
    assert "Past-paper-2022.pdf" in response.headers["content-disposition"]


@pytest.mark.parametrize("basis", [None, "", "   "])
def test_file_not_cleared_is_403(client, signed_in, db, storage_dir, basis) -> None:
    key = "b" * 32
    store(storage_dir, key)
    make_source(db, basis)
    make_material(db, 1, file_key=key)
    response = client.get(f"{API}/materials/{rid(1)}/file")
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert client.get(f"{API}/materials/{rid(1)}").json()["downloadable"] is False


def test_file_missing_is_404(client, signed_in, db) -> None:
    make_material(db, 1)  # no file at all
    make_material(db, 2, file_key="c" * 32)  # key stored, file gone from disk
    assert client.get(f"{API}/materials/{rid(1)}/file").status_code == 404
    assert client.get(f"{API}/materials/{rid(2)}/file").status_code == 404


def test_bookmark_is_idempotent_and_shows_on_cards(client, signed_in, db) -> None:
    make_material(db, 1)
    first = client.put(f"{API}/me/bookmarks/{rid(1)}", headers=signed_in)
    again = client.put(f"{API}/me/bookmarks/{rid(1)}", headers=signed_in)
    assert first.status_code == again.status_code == 200
    assert first.json() == again.json()
    assert first.json()["bookmarked"] is True and first.json()["resource_id"] == rid(1)
    assert db.bookmarks.count_documents({}) == 1
    assert client.get(f"{API}/materials").json()["items"][0]["bookmarked"] is True
    assert client.get(f"{API}/materials/{rid(1)}").json()["bookmarked"] is True


def test_remove_bookmark(client, signed_in, db) -> None:
    make_material(db, 1)
    client.put(f"{API}/me/bookmarks/{rid(1)}", headers=signed_in)
    assert client.delete(f"{API}/me/bookmarks/{rid(1)}", headers=signed_in).status_code == 204
    assert client.delete(f"{API}/me/bookmarks/{rid(1)}", headers=signed_in).status_code == 204
    assert db.bookmarks.count_documents({}) == 0
    assert client.delete(f"{API}/me/bookmarks/bad", headers=signed_in).status_code == 404


def test_bookmark_changes_need_the_csrf_token(client, signed_in, db) -> None:
    make_material(db, 1)
    assert client.put(f"{API}/me/bookmarks/{rid(1)}").status_code == 403
    assert db.bookmarks.count_documents({}) == 0


def test_bookmark_list_newest_first_leaves_out_withdrawn(client, signed_in, db) -> None:
    for n in (1, 2, 3):
        make_material(db, n)
        client.put(f"{API}/me/bookmarks/{rid(n)}", headers=signed_in)
    db.bookmarks.update_one(
        {"resource_id": ObjectId(rid(1))}, {"$set": {"created_at": NOW + timedelta(days=1)}}
    )
    db.resources.update_one({"_id": ObjectId(rid(2))}, {"$set": {"status": "WITHDRAWN"}})
    body = client.get(f"{API}/me/bookmarks").json()
    assert [i["id"] for i in body["items"]] == [rid(1), rid(3)]
    assert body["total"] == 2 and all(i["bookmarked"] for i in body["items"])
    page = client.get(f"{API}/me/bookmarks", params={"page_size": 1, "page": 2}).json()
    assert [i["id"] for i in page["items"]] == [rid(3)] and page["total"] == 2


def test_bookmarks_belong_to_their_owner(client, signed_in, db, register, login) -> None:
    make_material(db, 1)
    client.put(f"{API}/me/bookmarks/{rid(1)}", headers=signed_in)
    assert register(email="other@example.test").status_code == 201
    assert login(email="other@example.test").status_code == 200
    assert client.get(f"{API}/me/bookmarks").json()["total"] == 0
    assert client.get(f"{API}/materials").json()["items"][0]["bookmarked"] is False
