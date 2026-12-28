"""M10 FR-053 (D54): admins add and rename subjects, topics and sources. Synthetic data only."""

from datetime import date, timedelta

import pytest
from bson import ObjectId

from tests.factories.learning import SUBJECT, T1, make_subject, make_topic

BASE = "/api/v1/admin/catalogue"


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics", "sources", "audit_events"):
        db.drop_collection(name)
    make_subject(db)
    make_topic(db, T1)


def subject_body(**fields) -> dict:
    return {
        "code": "GSA",
        "name": "General Science",
        "group": "COMPULSORY",
        "display_order": 5,
        **fields,
    }


def source_body(**fields) -> dict:
    return {
        "publisher": "Federal Public Service Commission",
        "title": "Syllabus notice",
        "source_kind": "OFFICIAL_PAPER",
        "access_date": "2026-12-01",
        "permission_basis": "Public notice, cited",
        "url": "https://www.fpsc.gov.pk/",
        **fields,
    }


def test_admin_adds_a_subject_that_students_then_see(client, admin, db) -> None:
    response = client.post(f"{BASE}/subjects", json=subject_body(), headers=admin)
    assert response.status_code == 201, response.text
    stored = db.subjects.find_one({"_id": ObjectId(response.json()["id"])})
    existing = db.subjects.find_one({"_id": ObjectId(SUBJECT)})
    assert stored["syllabus_version"] == existing["syllabus_version"]
    assert stored["available_content_count"] == 0
    names = [s["name"] for s in client.get("/api/v1/subjects").json()["items"]]
    assert "General Science" in names
    audit = db.audit_events.find_one({"action": "SUBJECT_CREATED"})
    assert audit["entity_id"] == stored["_id"]


def test_a_duplicate_subject_code_is_a_conflict(client, admin, db) -> None:
    code = db.subjects.find_one({"_id": ObjectId(SUBJECT)})["code"]
    response = client.post(f"{BASE}/subjects", json=subject_body(code=code), headers=admin)
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "DUPLICATE_CODE"


def test_rename_a_subject_but_never_its_code(client, admin, db) -> None:
    url = f"{BASE}/subjects/{SUBJECT}"
    assert client.patch(url, json={"name": "Subject 1 (new)"}, headers=admin).status_code == 204
    assert db.subjects.find_one({"_id": ObjectId(SUBJECT)})["name"] == "Subject 1 (new)"
    assert client.patch(url, json={"code": "X"}, headers=admin).status_code == 422
    assert client.patch(url, json={}, headers=admin).status_code == 422
    assert client.patch(url, json={"name": None}, headers=admin).status_code == 422
    missing = f"{BASE}/subjects/{'0' * 24}"
    assert client.patch(missing, json={"name": "x"}, headers=admin).status_code == 404


def test_admin_adds_a_topic_and_a_subtopic(client, admin, db) -> None:
    body = {"subject_id": SUBJECT, "code": "PA-NEW", "name": "New topic", "display_order": 9}
    response = client.post(f"{BASE}/topics", json=body, headers=admin)
    assert response.status_code == 201, response.text
    topic = db.topics.find_one({"_id": ObjectId(response.json()["id"])})
    subject = db.subjects.find_one({"_id": ObjectId(SUBJECT)})
    assert topic["syllabus_version"] == subject["syllabus_version"] and topic["parent_id"] is None
    child = {**body, "code": "PA-NEW-1", "name": "Child", "parent_id": response.json()["id"]}
    assert client.post(f"{BASE}/topics", json=child, headers=admin).status_code == 201
    listed = client.get("/api/v1/topics", params={"subject_id": SUBJECT}).json()["items"]
    assert {"New topic", "Child"} <= {t["name"] for t in listed}
    assert client.post(f"{BASE}/topics", json=body, headers=admin).status_code == 409


def test_a_topic_needs_a_real_subject_and_a_parent_of_that_subject(client, admin, db) -> None:
    body = {"subject_id": "0" * 24, "code": "X1", "name": "x", "display_order": 1}
    assert client.post(f"{BASE}/topics", json=body, headers=admin).status_code == 404
    other = make_subject(db, "c" * 24, order=2)
    stray = {"subject_id": other, "code": "X1", "name": "x", "display_order": 1, "parent_id": T1}
    response = client.post(f"{BASE}/topics", json=stray, headers=admin)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["issue"] == "wrong_subject"


def test_rename_a_topic(client, admin, db) -> None:
    url = f"{BASE}/topics/{T1}"
    assert (
        client.patch(url, json={"name": "Renamed", "display_order": 3}, headers=admin).status_code
        == 204
    )
    topic = db.topics.find_one({"_id": ObjectId(T1)})
    assert (topic["name"], topic["display_order"]) == ("Renamed", 3)


def test_admin_adds_lists_and_edits_a_source(client, admin, db) -> None:
    response = client.post(f"{BASE}/sources", json=source_body(), headers=admin)
    assert response.status_code == 201, response.text
    source_id = response.json()["id"]
    stored = db.sources.find_one({"_id": ObjectId(source_id)})
    assert stored["reviewer_id"] is None and stored["file_hash"] is None
    listed = client.get(f"{BASE}/sources").json()
    assert listed[0]["access_date"] == "2026-12-01" and listed[0]["source_kind"] == "OFFICIAL_PAPER"
    url = f"{BASE}/sources/{source_id}"
    assert (
        client.patch(url, json={"title": "Syllabus notice 2026"}, headers=admin).status_code == 204
    )
    names = client.get("/api/v1/admin/sources").json()
    assert names[0]["title"] == "Syllabus notice 2026"


@pytest.mark.parametrize(
    "fields",
    [
        {"publisher": " "},
        {"source_kind": "BLOG"},
        {"url": "ftp://example.test"},
        {"access_date": (date.today() + timedelta(days=2)).isoformat()},
        {"permission_basis": ""},
        {"extra": True},
    ],
)
def test_bad_sources_are_refused(client, admin, fields) -> None:
    assert (
        client.post(f"{BASE}/sources", json=source_body(**fields), headers=admin).status_code == 422
    )


@pytest.mark.parametrize("code", ["lower", "", "A" * 21, "A B"])
def test_bad_codes_are_refused(client, admin, code) -> None:
    assert (
        client.post(f"{BASE}/subjects", json=subject_body(code=code), headers=admin).status_code
        == 422
    )


def test_students_cannot_change_the_catalogue(client, signed_in) -> None:
    assert (
        client.post(f"{BASE}/subjects", json=subject_body(), headers=signed_in).status_code == 403
    )
    assert client.post(f"{BASE}/sources", json=source_body(), headers=signed_in).status_code == 403
    assert client.get(f"{BASE}/sources").status_code == 403
