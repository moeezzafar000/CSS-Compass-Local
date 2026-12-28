"""A1.15: optional author and chapters on resources (FR-009, FR-060, FR-062)."""

import pytest
from bson import ObjectId

from tests.content_samples import MATERIALS, material
from tests.factories.learning import T1, make_subject, make_topic
from tests.test_study_material import API, make_material, make_source

CHAPTERS = [
    {"title": "The synthetic opening", "pages": "1-20"},
    {"title": "A chapter with no pages recorded"},
]


def book(**overrides) -> dict:
    return material(type="BOOK", author="Synthetic Author", chapters=CHAPTERS, **overrides)


def create(client, headers, body: dict) -> str:
    response = client.post(MATERIALS, json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


def stored(db, resource_id: str) -> dict:
    return db.resources.find_one({"_id": ObjectId(resource_id)})


# ---- admin routes ------------------------------------------------------------------------


def test_a_book_keeps_its_author_and_chapters_and_the_admin_reads_them(client, admin, db) -> None:
    resource_id = create(client, admin, book())
    document = stored(db, resource_id)
    assert document["author"] == "Synthetic Author"
    # A chapter without pages stores only a title: nothing is filled in for it.
    assert document["chapters"] == CHAPTERS
    detail = client.get(f"{MATERIALS}/{resource_id}").json()
    assert detail["author"] == "Synthetic Author" and detail["chapters"] == CHAPTERS


def test_a_resource_without_them_keeps_its_exact_earlier_shape(client, admin, db) -> None:
    resource_id = create(client, admin, material(type="BOOK"))
    document = stored(db, resource_id)
    assert "author" not in document and "chapters" not in document
    detail = client.get(f"{MATERIALS}/{resource_id}").json()
    assert detail["author"] is None and detail["chapters"] == []


def test_author_is_allowed_on_any_type_but_chapters_only_on_a_book(client, admin) -> None:
    assert (
        client.post(MATERIALS, json=material(author="A. Writer"), headers=admin).status_code == 201
    )
    response = client.post(MATERIALS, json=material(chapters=CHAPTERS), headers=admin)
    assert response.status_code == 422
    fields = [(f["path"], f["issue"]) for f in response.json()["error"]["fields"]]
    assert ("chapters", "not_allowed_for_type") in fields


@pytest.mark.parametrize(
    "overrides",
    [
        {"author": ""},
        {"author": "   "},
        {"author": "x" * 201},
        {"author": 7},
        {"chapters": []},
        {"chapters": [{"title": ""}]},
        {"chapters": [{"title": "t" * 201}]},
        {"chapters": [{"title": "ok", "pages": ""}]},
        {"chapters": [{"title": "ok", "pages": "p" * 41}]},
        {"chapters": [{"title": "ok", "number": 3}]},
        {"chapters": ["One", "Two"]},
        {"chapters": [{"title": f"c{n}"} for n in range(61)]},
    ],
)
def test_bad_details_are_422_and_store_nothing(client, admin, db, overrides) -> None:
    response = client.post(MATERIALS, json=material(type="BOOK", **overrides), headers=admin)
    assert response.status_code == 422
    assert db.resources.count_documents({}) == 0


def test_the_values_are_trimmed_and_the_limits_are_allowed(client, admin, db) -> None:
    body = material(
        type="BOOK",
        author="  " + "a" * 200 + "  ",
        chapters=[{"title": "  Spaced  ", "pages": " 4-9 "}]
        + [{"title": f"c{n}"} for n in range(59)],
    )
    document = stored(db, create(client, admin, body))
    assert document["author"] == "a" * 200
    assert document["chapters"][0] == {"title": "Spaced", "pages": "4-9"}
    assert len(document["chapters"]) == 60


def test_editing_changes_clears_and_keeps_them(client, admin, db) -> None:
    resource_id = create(client, admin, book())
    url = f"{MATERIALS}/{resource_id}"
    renamed = client.patch(url, json={"expected_revision": 1, "title": "Renamed"}, headers=admin)
    assert renamed.status_code == 200
    assert stored(db, resource_id)["author"] == "Synthetic Author"  # untouched by other edits

    body = {"expected_revision": 2, "author": "Other Author", "chapters": [{"title": "Only"}]}
    assert client.patch(url, json=body, headers=admin).status_code == 200
    document = stored(db, resource_id)
    assert document["author"] == "Other Author" and document["chapters"] == [{"title": "Only"}]

    cleared = {"expected_revision": 3, "author": None, "chapters": None}
    assert client.patch(url, json=cleared, headers=admin).status_code == 200
    detail = client.get(url).json()
    assert detail["author"] is None and detail["chapters"] == []


def test_chapters_cannot_be_added_to_a_note_by_an_edit(client, admin) -> None:
    url = f"{MATERIALS}/{create(client, admin, material())}"
    response = client.patch(
        url, json={"expected_revision": 1, "chapters": [{"title": "x"}]}, headers=admin
    )
    assert response.status_code == 422


def test_the_admin_list_carries_the_author(client, admin) -> None:
    create(client, admin, book())
    create(client, admin, material(title="Plain note"))
    items = client.get(MATERIALS).json()["items"]
    assert sorted(i["author"] or "" for i in items) == ["", "Synthetic Author"]


# ---- the student side --------------------------------------------------------------------


@pytest.fixture
def library(db, signed_in) -> None:
    for name in ("subjects", "topics", "sources"):
        db.drop_collection(name)
    make_subject(db)
    make_topic(db, T1)
    make_source(db)


def test_a_book_page_has_author_chapters_and_no_file_key(client, db, library) -> None:
    rid = make_material(db, 1, type="BOOK", author="Synthetic Author", chapters=CHAPTERS)
    body = client.get(f"{API}/materials/{rid}").json()
    assert body["author"] == "Synthetic Author" and body["chapters"] == CHAPTERS
    assert "file_key" not in body
    card = client.get(f"{API}/materials", params={"type": "BOOK"}).json()["items"][0]
    assert card["author"] == "Synthetic Author" and "chapters" not in card


def test_missing_details_are_reported_as_missing_never_invented(client, db, library) -> None:
    rid = make_material(db, 1, type="BOOK")  # a record from before A1.15
    body = client.get(f"{API}/materials/{rid}").json()
    assert body["author"] is None and body["chapters"] == []
    card = client.get(f"{API}/materials").json()["items"][0]
    assert card["author"] is None


def test_books_are_found_by_subject_and_topic(client, db, library) -> None:
    make_material(db, 1, type="BOOK", author="Synthetic Author")
    make_material(db, 2, type="BOOK", topic_ids=[])
    make_material(db, 3)  # a note
    by_topic = client.get(f"{API}/materials", params={"type": "BOOK", "topic_id": T1})
    assert [i["title"] for i in by_topic.json()["items"]] == ["Constitution notes 1"]
    from tests.factories.learning import SUBJECT

    by_subject = client.get(f"{API}/materials", params={"type": "BOOK", "subject_id": SUBJECT})
    assert by_subject.json()["total"] == 2


def test_an_unpublished_book_shows_nothing_to_students(client, db, library) -> None:
    rid = make_material(db, 1, type="BOOK", author="Hidden Author", status="DRAFT")
    assert client.get(f"{API}/materials/{rid}").status_code == 404
    assert client.get(f"{API}/materials").json()["total"] == 0
