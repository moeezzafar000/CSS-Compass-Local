"""M13: API-24 GET /lectures and GET /lectures/{id}. Synthetic data, inserted directly."""

from datetime import timedelta

import pytest
from bson import ObjectId

from app.services.clock import utc_now
from tests.factories.learning import OTHER_SUBJECT, SUBJECT, T1, T2, make_subject, make_topic

LECTURES = "/api/v1/lectures"
URL = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
NOW = utc_now()


def make_lecture(db, n: int = 1, **fields) -> str:
    document = {
        "_id": ObjectId(f"e{n:023x}"),
        "type": "VIDEO",
        "title": f"Lecture {n}",
        "subject_id": ObjectId(SUBJECT),
        "topic_ids": [ObjectId(T1)],
        "year": None,
        "source_id": ObjectId("c" * 24),
        "file_key": None,
        "video_url": URL,
        "channel": "Synthetic Channel",
        "duration_min": 30,
        "status": "PUBLISHED",
        "revision": 1,
        "updated_at": NOW - timedelta(minutes=n),
        **fields,
    }
    db.resources.insert_one(document)
    return str(document["_id"])


@pytest.fixture(autouse=True)
def _clean_catalogue(db) -> None:
    for name in ("subjects", "topics"):
        db.drop_collection(name)


@pytest.fixture
def catalogue(db) -> None:
    make_subject(db)
    make_subject(db, OTHER_SUBJECT, order=2)
    make_topic(db, T1)
    make_topic(db, T2, order=2)


def test_requires_a_session(client) -> None:
    assert client.get(LECTURES).status_code == 401


def test_empty_list(client, signed_in) -> None:
    body = client.get(LECTURES).json()
    assert body == {"items": [], "page": 1, "page_size": 20, "total": 0}


def test_card_shape(client, signed_in, db, catalogue) -> None:
    lecture_id = make_lecture(db)
    [card] = client.get(LECTURES).json()["items"]
    assert card == {
        "id": lecture_id,
        "type": "VIDEO",
        "title": "Lecture 1",
        "subject_id": SUBJECT,
        "topic_ids": [T1],
        "year": None,
        "author": None,
        "source": None,
        "has_file": False,
        "bookmarked": False,
        "video_url": URL,
        "youtube_video_id": "dQw4w9WgXcQ",
        "channel": "Synthetic Channel",
        "duration_min": 30,
        "subject_name": "Subject 1",
        "topic_names": ["Topic 1"],
    }


def test_only_published_videos_are_listed(client, signed_in, db, catalogue) -> None:
    make_lecture(db, 1)
    for n, status in enumerate(("DRAFT", "PENDING_REVIEW", "REJECTED", "WITHDRAWN"), start=2):
        make_lecture(db, n, status=status)
    make_lecture(db, 7, type="NOTE", video_url=None)
    body = client.get(LECTURES).json()
    assert [item["title"] for item in body["items"]] == ["Lecture 1"]
    assert body["total"] == 1


def test_admin_can_read_the_list_too(client, admin, db, catalogue) -> None:
    make_lecture(db)
    assert client.get(LECTURES).json()["total"] == 1


def test_filter_by_subject_and_topic(client, signed_in, db, catalogue) -> None:
    make_lecture(db, 1)
    make_lecture(db, 2, subject_id=ObjectId(OTHER_SUBJECT), topic_ids=[ObjectId(T2)])
    make_lecture(db, 3, topic_ids=[ObjectId(T1), ObjectId(T2)])

    def titles(**params) -> list[str]:
        return [i["title"] for i in client.get(LECTURES, params=params).json()["items"]]

    assert titles(subject_id=OTHER_SUBJECT) == ["Lecture 2"]
    assert titles(subject_id=SUBJECT) == ["Lecture 1", "Lecture 3"]
    assert titles(topic_id=T2) == ["Lecture 2", "Lecture 3"]
    assert titles(subject_id=SUBJECT, topic_id=T2) == ["Lecture 3"]


def test_paging(client, signed_in, db, catalogue) -> None:
    for n in range(1, 6):
        make_lecture(db, n)
    first = client.get(LECTURES, params={"page_size": 2}).json()
    last = client.get(LECTURES, params={"page_size": 2, "page": 3}).json()
    assert (first["total"], first["page"], first["page_size"]) == (5, 1, 2)
    assert [i["title"] for i in first["items"]] == ["Lecture 1", "Lecture 2"]
    assert [i["title"] for i in last["items"]] == ["Lecture 5"]


@pytest.mark.parametrize(
    "params",
    [
        {"subject_id": "nope"},
        {"topic_id": "123"},
        {"page": 0},
        {"page_size": 51},
        {"page_size": 0},
        {"unknown": "x"},
    ],
)
def test_bad_query_is_422(client, signed_in, params) -> None:
    assert client.get(LECTURES, params=params).status_code == 422


def test_missing_optional_details_are_null(client, signed_in, db, catalogue) -> None:
    make_lecture(db, channel=None, duration_min=None)
    [card] = client.get(LECTURES).json()["items"]
    assert (card["channel"], card["duration_min"]) == (None, None)


def test_a_link_that_is_not_youtube_has_no_video_id(client, signed_in, db, catalogue) -> None:
    make_lecture(db, video_url="https://lectures.example.test/watch/lec-pa-1")
    [card] = client.get(LECTURES).json()["items"]
    assert card["youtube_video_id"] is None


def test_unknown_subject_still_lists(client, signed_in, db) -> None:
    make_lecture(db)  # no subjects or topics collection rows at all
    [card] = client.get(LECTURES).json()["items"]
    assert (card["subject_name"], card["topic_names"]) == (None, [])


def test_read_one(client, signed_in, db, catalogue) -> None:
    lecture_id = make_lecture(db)
    body = client.get(f"{LECTURES}/{lecture_id}").json()
    assert (body["id"], body["youtube_video_id"], body["subject_name"]) == (
        lecture_id,
        "dQw4w9WgXcQ",
        "Subject 1",
    )


@pytest.mark.parametrize("status", ["DRAFT", "PENDING_REVIEW", "REJECTED", "WITHDRAWN"])
def test_read_one_hides_unpublished(client, signed_in, db, catalogue, status) -> None:
    lecture_id = make_lecture(db, status=status)
    assert client.get(f"{LECTURES}/{lecture_id}").status_code == 404


def test_read_one_hides_other_resource_types(client, signed_in, db, catalogue) -> None:
    lecture_id = make_lecture(db, type="NOTE")
    assert client.get(f"{LECTURES}/{lecture_id}").status_code == 404


@pytest.mark.parametrize("lecture_id", ["nope", "f" * 24])
def test_read_one_unknown_is_404(client, signed_in, lecture_id) -> None:
    assert client.get(f"{LECTURES}/{lecture_id}").status_code == 404
