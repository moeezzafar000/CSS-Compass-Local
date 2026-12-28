"""M13: a VIDEO resource is a YouTube link, never a file. Both create and revise enforce it."""

import pytest

from tests.content_samples import MATERIALS, material

WATCH = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"


def video(**overrides) -> dict:
    return material(type="VIDEO", body_markdown=None, **{"video_url": WATCH, **overrides})


def paths(response) -> list[tuple[str, str]]:
    return [(f["path"], f["issue"]) for f in response.json()["error"]["fields"]]


@pytest.mark.parametrize(
    "url",
    [
        WATCH,
        "https://youtube.com/watch?v=dQw4w9WgXcQ&t=30s",
        "https://m.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ",
        "https://youtu.be/dQw4w9WgXcQ?t=10",
        "https://www.youtube.com/embed/dQw4w9WgXcQ",
        "https://www.youtube-nocookie.com/embed/dQw4w9WgXcQ",
        "https://www.youtube.com/shorts/dQw4w9WgXcQ",
    ],
)
def test_youtube_links_are_accepted(client, admin, url) -> None:
    assert client.post(MATERIALS, json=video(video_url=url), headers=admin).status_code == 201


@pytest.mark.parametrize(
    "url",
    [
        "https://video.example.test/1",
        "https://vimeo.com/123456789",
        "http://www.youtube.com/watch?v=dQw4w9WgXcQ",  # not https
        "https://www.youtube.com/@somechannel",
        "https://www.youtube.com/playlist?list=PL1234567890A",
        "https://www.youtube.com/results?search_query=css",
        "https://www.youtube.com/watch?v=short",
        "https://www.youtube.com/watch?v=dQw4w9WgXcQ&v=aaaaaaaaaaa",
        "https://youtube.com.evil.test/watch?v=dQw4w9WgXcQ",
        "https://evil.test/watch?v=dQw4w9WgXcQ",
        "https://user:pass@www.youtube.com/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com:8443/watch?v=dQw4w9WgXcQ",
        "https://www.youtube.com/",
        "https://youtu.be/",
        "https://example.test/video.mp4",
    ],
)
def test_other_links_are_rejected(client, admin, db, url) -> None:
    response = client.post(MATERIALS, json=video(video_url=url), headers=admin)
    assert response.status_code == 422
    assert paths(response) == [("video_url", "not_a_youtube_link")]
    assert db.resources.count_documents({}) == 0


def test_a_video_needs_a_link(client, admin) -> None:
    response = client.post(MATERIALS, json=video(video_url=None), headers=admin)
    assert paths(response) == [("video_url", "required")]


def test_a_video_is_never_a_file(client, admin) -> None:
    upload = client.post(
        "/api/v1/admin/files", files={"file": ("a.pdf", b"%PDF-1.7")}, headers=admin
    )
    file_key = upload.json()["file_key"]
    response = client.post(MATERIALS, json=video(file_key=file_key), headers=admin)
    assert response.status_code == 422
    assert paths(response) == [("file_key", "not_allowed_for_type")]


def test_revising_to_another_site_is_rejected(client, admin, db) -> None:
    resource_id = client.post(MATERIALS, json=video(), headers=admin).json()["id"]
    response = client.patch(
        f"{MATERIALS}/{resource_id}",
        json={"expected_revision": 1, "video_url": "https://vimeo.com/123456789"},
        headers=admin,
    )
    assert response.status_code == 422
    assert paths(response) == [("video_url", "not_a_youtube_link")]
    assert db.resources.find_one()["revision"] == 1


def test_revising_to_another_youtube_link_is_accepted(client, admin, db) -> None:
    resource_id = client.post(MATERIALS, json=video(), headers=admin).json()["id"]
    response = client.patch(
        f"{MATERIALS}/{resource_id}",
        json={"expected_revision": 1, "video_url": "https://youtu.be/aaaaaaaaaaa"},
        headers=admin,
    )
    assert response.status_code == 200
