import pytest
from bson import ObjectId

from tests.content_samples import QUESTIONS, TOPIC, mcq, written

OTHER_TOPIC = "e" * 24


def create(client, headers, body) -> dict:
    response = client.post(QUESTIONS, json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()


def test_list_shows_a_preview_and_no_key(client, admin) -> None:
    created = create(client, admin, mcq(prompt="p" * 400))
    body = client.get(QUESTIONS).json()
    assert (body["total"], body["page"], body["page_size"]) == (1, 1, 20)
    [item] = body["items"]
    assert set(item) == {
        "id",
        "question_id",
        "version",
        "type",
        "status",
        "prompt_preview",
        "updated_at",
        "past_paper",
    }
    assert item["past_paper"] is None
    assert (item["id"], item["question_id"]) == (created["id"], created["question_id"])
    assert item["prompt_preview"] == "p" * 160


def test_list_filters_and_pages(client, admin, db) -> None:
    first = create(client, admin, mcq())["id"]
    essay = create(client, admin, written("ESSAY", word_limit=100, topic_ids=[OTHER_TOPIC]))["id"]
    db.question_versions.update_one({"_id": ObjectId(essay)}, {"$set": {"status": "PUBLISHED"}})

    def listed(**params) -> list[str]:
        body = client.get(QUESTIONS, params=params).json()
        return sorted(item["id"] for item in body["items"])

    assert listed() == sorted([first, essay])
    assert listed(type="ESSAY") == [essay]
    assert listed(status="DRAFT") == [first]
    assert listed(topic_id=TOPIC) == [first]
    assert listed(topic_id=OTHER_TOPIC, status="DRAFT") == []
    page = client.get(QUESTIONS, params={"page_size": 1, "page": 2}).json()
    assert (page["total"], len(page["items"])) == (2, 1)


@pytest.mark.parametrize(
    ("params", "path"),
    [
        ({"topic_id": "x"}, "topic_id"),
        ({"type": "RIDDLE"}, "type"),
        ({"page_size": 99}, "page_size"),
    ],
)
def test_bad_query_is_422(client, admin, params, path) -> None:
    response = client.get(QUESTIONS, params=params)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["path"] == path


def test_read_returns_the_full_version_with_its_key(client, admin) -> None:
    created = create(client, admin, mcq())
    body = client.get(f"{QUESTIONS}/{created['id']}").json()
    assert body["key"] == {"option_id": "b"}
    assert body["options"][1] == {"id": "b", "text": "Second"}
    assert (body["version"], body["revision"], body["status"]) == (1, 1, "DRAFT")
    assert body["topic_ids"] == [TOPIC]
    assert body["question_id"] == created["question_id"]
    assert (body["assessment_mode"], body["generated"]) == ("OBJECTIVE", False)
    assert body["rubric_version_id"] is None


def test_read_shows_the_declared_mode_for_an_older_essay(client, admin, db) -> None:
    """D51: essays stored as SEMANTIC before the fix are shown as REVIEWER."""
    created = create(client, admin, written("ESSAY", word_limit=3000))
    db.question_versions.update_one(
        {"_id": ObjectId(created["id"])}, {"$set": {"assessment_mode": "SEMANTIC"}}
    )
    body = client.get(f"{QUESTIONS}/{created['id']}").json()
    assert body["assessment_mode"] == "REVIEWER"


@pytest.mark.parametrize("version_id", ["0" * 24, "not-an-id"])
def test_read_unknown_question_is_404(client, admin, version_id) -> None:
    response = client.get(f"{QUESTIONS}/{version_id}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
