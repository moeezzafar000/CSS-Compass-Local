"""Publishing a resource needs a real source (FR-039)."""

from bson import ObjectId

from tests.content_samples import MATERIALS, SOURCE, material


def review(client, headers, item_id, decision, revision):
    body = {"decision": decision, "expected_revision": revision}
    return client.post(
        f"/api/v1/admin/content/resource/{item_id}/review", json=body, headers=headers
    )


def test_approve_needs_an_existing_source(client, admin, db) -> None:
    db.sources.delete_many({})
    item_id = client.post(MATERIALS, json=material(), headers=admin).json()["id"]
    assert review(client, admin, item_id, "SUBMIT", 1).status_code == 200
    response = review(client, admin, item_id, "APPROVE", 2)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["path"] == "source_id"
    assert db.resources.find_one()["status"] == "PENDING_REVIEW"

    db.sources.insert_one({"_id": ObjectId(SOURCE), "publisher": "Test"})
    assert review(client, admin, item_id, "APPROVE", 2).json()["status"] == "PUBLISHED"
