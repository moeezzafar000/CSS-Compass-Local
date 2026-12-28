import pytest
from bson import ObjectId

from tests.content_samples import MATERIALS, SOURCE, SUBJECT, TOPIC, material


def create(client, headers, **overrides):
    return client.post(MATERIALS, json=material(**overrides), headers=headers)


def patch(client, headers, resource_id, **body):
    return client.patch(f"{MATERIALS}/{resource_id}", json=body, headers=headers)


def paths(response) -> list[str]:
    return [f["path"] for f in response.json()["error"]["fields"]]


def test_create_stores_a_draft(client, admin, db) -> None:
    response = create(client, admin)
    assert response.status_code == 201
    body = response.json()
    assert (body["revision"], body["status"]) == (1, "DRAFT")
    stored = db.resources.find_one({"_id": ObjectId(body["id"])})
    assert stored["subject_id"] == ObjectId(SUBJECT)
    assert stored["topic_ids"] == [ObjectId(TOPIC)]
    assert stored["source_id"] == ObjectId(SOURCE)
    assert (stored["reviewer_id"], stored["published_at"]) == (None, None)
    assert stored["updated_at"]


@pytest.mark.parametrize(
    "overrides",
    [
        {"type": "PAPER", "year": 2024},
        {"type": "VIDEO", "body_markdown": None, "video_url": "https://youtu.be/dQw4w9WgXcQ"},
        {"type": "ARTICLE", "canonical_url": "https://news.example.test/1"},
    ],
    ids=["paper", "video", "article"],
)
def test_create_each_kind(client, admin, overrides) -> None:
    assert create(client, admin, **overrides).status_code == 201


def test_create_with_an_uploaded_file(client, admin) -> None:
    upload = client.post(
        "/api/v1/admin/files", files={"file": ("a.pdf", b"%PDF-1.7")}, headers=admin
    )
    file_key = upload.json()["file_key"]
    response = create(client, admin, type="BOOK", body_markdown=None, file_key=file_key)
    assert response.status_code == 201


@pytest.mark.parametrize(
    ("overrides", "path"),
    [
        ({"body_markdown": None}, "body_markdown"),
        ({"video_url": "https://youtu.be/dQw4w9WgXcQ"}, "video_url"),
        ({"type": "VIDEO"}, "video_url"),
        ({"type": "ARTICLE"}, "canonical_url"),
        ({"file_key": "0" * 32}, "file_key"),
        ({"file_key": "../../etc/passwd"}, "file_key"),
        ({"type": "VIDEO", "video_url": "javascript:alert(1)"}, "video_url"),
        ({"title": "  "}, "title"),
        ({"body_markdown": "   "}, "body_markdown"),
        ({"subject_id": "nope"}, "subject_id"),
        ({"topic_ids": []}, "topic_ids"),
        ({"topic_ids": [TOPIC, TOPIC]}, "topic_ids"),
        ({"year": 1800}, "year"),
        ({"status": "PUBLISHED"}, "status"),
        ({"revision": 7}, "revision"),
        ({"reviewer_id": SOURCE}, "reviewer_id"),
    ],
)
def test_invalid_material_is_422(client, admin, db, overrides, path) -> None:
    response = create(client, admin, **overrides)
    assert response.status_code == 422
    assert paths(response) == [path]
    assert db.resources.count_documents({}) == 0


def test_patch_bumps_the_revision(client, admin, db) -> None:
    resource_id = create(client, admin, year=2020).json()["id"]
    response = patch(client, admin, resource_id, expected_revision=1, title="New", year=None)
    assert response.json() == {"id": resource_id, "revision": 2, "status": "DRAFT"}
    stored = db.resources.find_one()
    assert (stored["title"], stored["year"]) == ("New", None)
    assert stored["body_markdown"]  # untouched


def test_stale_revision_is_409(client, admin, db) -> None:
    resource_id = create(client, admin).json()["id"]
    assert patch(client, admin, resource_id, expected_revision=1, title="One").status_code == 200
    response = patch(client, admin, resource_id, expected_revision=1, title="Two")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "REVISION_CONFLICT"
    assert db.resources.find_one()["title"] == "One"


@pytest.mark.parametrize("status", ["PENDING_REVIEW", "PUBLISHED", "WITHDRAWN"])
def test_cannot_edit_outside_draft_or_rejected(client, admin, db, status) -> None:
    resource_id = create(client, admin).json()["id"]
    db.resources.update_one({}, {"$set": {"status": status}})
    response = patch(client, admin, resource_id, expected_revision=1, title="No")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "INVALID_TRANSITION"


def test_editing_a_rejected_item_returns_it_to_draft(client, admin, db) -> None:
    resource_id = create(client, admin).json()["id"]
    db.resources.update_one({}, {"$set": {"status": "REJECTED"}})
    response = patch(client, admin, resource_id, expected_revision=1, title="Fixed")
    assert response.json()["status"] == "DRAFT"


@pytest.mark.parametrize(
    ("changes", "path"),
    [
        ({"title": None}, "title"),
        ({"type": "VIDEO"}, "type"),
        ({"status": "PUBLISHED"}, "status"),
        ({"body_markdown": None}, "body_markdown"),  # the merged note would have no content
        ({}, "body"),
    ],
)
def test_invalid_patch_is_422(client, admin, db, changes, path) -> None:
    resource_id = create(client, admin).json()["id"]
    response = patch(client, admin, resource_id, expected_revision=1, **changes)
    assert response.status_code == 422
    assert paths(response) == [path]
    assert db.resources.find_one()["revision"] == 1


@pytest.mark.parametrize("resource_id", ["0" * 24, "not-an-id"])
def test_patch_unknown_resource_is_404(client, admin, resource_id) -> None:
    assert patch(client, admin, resource_id, expected_revision=1, title="x").status_code == 404
