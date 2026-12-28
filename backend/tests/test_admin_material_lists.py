from datetime import timedelta

import pytest
from bson import ObjectId

from app.services.clock import utc_now
from tests.content_samples import MATERIALS, SOURCE, material


def create(client, headers, **overrides) -> str:
    response = client.post(MATERIALS, json=material(**overrides), headers=headers)
    assert response.status_code == 201
    return response.json()["id"]


def set_fields(db, resource_id: str, **fields) -> None:
    db.resources.update_one({"_id": ObjectId(resource_id)}, {"$set": fields})


def withdraw(client, headers, resource_id, **body):
    return client.request("DELETE", f"{MATERIALS}/{resource_id}", json=body, headers=headers)


def test_empty_list(client, admin) -> None:
    assert client.get(MATERIALS).json() == {"items": [], "page": 1, "page_size": 20, "total": 0}


def test_card_shape_hides_file_key_and_body(client, admin) -> None:
    upload = client.post(
        "/api/v1/admin/files", files={"file": ("a.pdf", b"%PDF-1.7")}, headers=admin
    )
    file_key = upload.json()["file_key"]
    create(client, admin, file_key=file_key, year=2024)
    response = client.get(MATERIALS)
    [card] = response.json()["items"]
    assert set(card) == {
        "id",
        "type",
        "title",
        "subject_id",
        "topic_ids",
        "year",
        "author",
        "source",
        "source_id",
        "has_file",
        "bookmarked",
        "status",
        "revision",
        "updated_at",
    }
    assert (card["source"], card["source_id"]) == (None, SOURCE)
    assert (card["has_file"], card["bookmarked"], card["status"]) == (True, False, "DRAFT")
    assert file_key not in response.text
    assert "Team-written test text" not in response.text


def test_pages_are_newest_first_and_counted(client, admin, db) -> None:
    ids = [create(client, admin, title=f"Note {n}") for n in range(5)]
    for age, resource_id in enumerate(ids):
        set_fields(db, resource_id, updated_at=utc_now() - timedelta(minutes=age))
    first = client.get(MATERIALS, params={"page_size": 2}).json()
    last = client.get(MATERIALS, params={"page_size": 2, "page": 3}).json()
    assert (first["total"], first["page"], first["page_size"]) == (5, 1, 2)
    assert [c["id"] for c in first["items"]] == ids[:2]
    assert [c["id"] for c in last["items"]] == ids[4:]
    assert client.get(MATERIALS, params={"page": 9}).json()["items"] == []


def test_filters_by_status_and_type(client, admin, db) -> None:
    note = create(client, admin)
    paper = create(client, admin, type="PAPER", year=2021)  # a paper needs its year
    set_fields(db, paper, status="PUBLISHED")

    def listed(**params) -> list[str]:
        body = client.get(MATERIALS, params=params).json()
        assert body["total"] == len(body["items"])
        return sorted(c["id"] for c in body["items"])

    assert listed() == sorted([note, paper])
    assert listed(status="PUBLISHED") == [paper]
    assert listed(type="NOTE") == [note]
    assert listed(status="PUBLISHED", type="NOTE") == []


@pytest.mark.parametrize(
    ("params", "path"),
    [
        ({"page": 0}, "page"),
        ({"page": 10**30}, "page"),
        ({"page_size": 0}, "page_size"),
        ({"page_size": 51}, "page_size"),
        ({"status": "LIVE"}, "status"),
        ({"type": "PODCAST"}, "type"),
    ],
)
def test_bad_query_is_422(client, admin, params, path) -> None:
    response = client.get(MATERIALS, params=params)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["path"] == path


def test_delete_withdraws_and_audits(client, admin, db) -> None:
    resource_id = create(client, admin)
    set_fields(db, resource_id, status="PUBLISHED")
    response = withdraw(client, admin, resource_id, expected_revision=1, reason="Outdated")
    assert response.status_code == 204
    assert response.content == b""
    stored = db.resources.find_one()
    assert (stored["status"], stored["revision"]) == ("WITHDRAWN", 2)  # kept, not removed
    event = db.audit_events.find_one()
    assert (event["action"], event["reason"], event["revision"]) == ("WITHDRAW", "Outdated", 2)


@pytest.mark.parametrize(
    ("status", "revision", "code"),
    [
        ("DRAFT", 1, "INVALID_TRANSITION"),
        ("WITHDRAWN", 1, "INVALID_TRANSITION"),
        ("PUBLISHED", 9, "REVISION_CONFLICT"),
    ],
)
def test_delete_conflicts_are_409(client, admin, db, status, revision, code) -> None:
    resource_id = create(client, admin)
    set_fields(db, resource_id, status=status)
    response = withdraw(client, admin, resource_id, expected_revision=revision, reason="x")
    assert response.status_code == 409
    assert response.json()["error"]["code"] == code
    assert db.audit_events.count_documents({}) == 0


@pytest.mark.parametrize(
    ("body", "path"),
    [
        ({"expected_revision": 1}, "reason"),
        ({"expected_revision": 1, "reason": " "}, "reason"),
        ({"reason": "x"}, "expected_revision"),
        ({"expected_revision": 1, "reason": "x", "status": "DRAFT"}, "status"),
    ],
)
def test_delete_with_a_bad_body_is_422(client, admin, db, body, path) -> None:
    resource_id = create(client, admin)
    response = withdraw(client, admin, resource_id, **body)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["path"] == path


@pytest.mark.parametrize("resource_id", ["0" * 24, "not-an-id"])
def test_delete_unknown_resource_is_404(client, admin, resource_id) -> None:
    response = withdraw(client, admin, resource_id, expected_revision=1, reason="x")
    assert response.status_code == 404
