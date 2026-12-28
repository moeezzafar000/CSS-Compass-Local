"""API-54: read one material."""

import pytest

from tests.content_samples import MATERIALS, SOURCE, SUBJECT, TOPIC, material


def create(client, headers, **overrides) -> str:
    response = client.post(MATERIALS, json=material(**overrides), headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def test_read_returns_the_saved_content(client, admin) -> None:
    resource_id = create(client, admin, year=2024, canonical_url="https://example.test/note")
    response = client.get(f"{MATERIALS}/{resource_id}")
    assert response.status_code == 200
    body = response.json()
    assert body.pop("updated_at")
    assert body == {
        "id": resource_id,
        "type": "NOTE",
        "title": "Synthetic note",
        "subject_id": SUBJECT,
        "topic_ids": [TOPIC],
        "year": 2024,
        "source": None,
        "source_id": SOURCE,
        "has_file": False,
        "bookmarked": False,
        "status": "DRAFT",
        "revision": 1,
        "body_markdown": material()["body_markdown"],
        "video_url": None,
        "canonical_url": "https://example.test/note",
        "author": None,
        "chapters": [],
    }


def test_read_a_video(client, admin) -> None:
    url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
    resource_id = create(client, admin, type="VIDEO", body_markdown=None, video_url=url)
    body = client.get(f"{MATERIALS}/{resource_id}").json()
    assert (body["video_url"], body["body_markdown"]) == (url, None)


def test_read_never_exposes_the_file_key(client, admin) -> None:
    upload = client.post(
        "/api/v1/admin/files", files={"file": ("a.pdf", b"%PDF-1.7")}, headers=admin
    )
    file_key = upload.json()["file_key"]
    resource_id = create(client, admin, type="BOOK", body_markdown=None, file_key=file_key)
    response = client.get(f"{MATERIALS}/{resource_id}")
    assert response.json()["has_file"] is True
    assert "file_key" not in response.json()
    assert file_key not in response.text


@pytest.mark.parametrize("status", ["PENDING_REVIEW", "PUBLISHED", "REJECTED", "WITHDRAWN"])
def test_read_any_status(client, admin, db, status) -> None:
    resource_id = create(client, admin)
    db.resources.update_one({}, {"$set": {"status": status}})
    assert client.get(f"{MATERIALS}/{resource_id}").json()["status"] == status


@pytest.mark.parametrize("resource_id", ["0" * 24, "not-an-id"])
def test_read_unknown_resource_is_404(client, admin, resource_id) -> None:
    response = client.get(f"{MATERIALS}/{resource_id}")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
