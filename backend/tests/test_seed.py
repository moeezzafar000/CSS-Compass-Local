"""The demo seed: fixtures are valid, loading is repeatable, and the app accepts the data."""

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.db import get_client
from scripts import seed
from scripts.seed_build import FixtureError, build, stable_id

REPO = Path(__file__).resolve().parents[2]
ORIGIN = "http://localhost:5173"


def test_fixtures_cover_what_the_demo_needs() -> None:
    data = build(publish=True).documents
    assert len(data["subjects"]) == 6
    assert {s["group"] for s in data["subjects"]} == {"COMPULSORY"}
    assert all(d["code"] and d["name"] for d in data["topics"])
    questions = data["question_versions"]
    assert sum(q["type"] == "MCQ" for q in questions) == 30
    descriptive = [q for q in questions if q["type"] == "DESCRIPTIVE" and "past_paper" not in q]
    assert len(descriptive) == 6
    assert sum("past_paper" in q for q in questions) >= 5
    rubrics = {r["_id"]: r for r in data["rubric_versions"]}
    assert sorted(r["question_type"] for r in rubrics.values()) == ["DESCRIPTIVE"] * 6 + [
        "ESSAY",
        "PRECIS",
    ]
    assert all(r["status"] == "PUBLISHED" and r["approved_by"] for r in rubrics.values())
    for question in questions:
        if question["rubric_version_id"] is not None:
            rubric = rubrics[question["rubric_version_id"]]
            assert rubric["question_type"] == question["type"]
            assert question["key"]["model_answer"] == rubric["model_answer"]
    assert sum(r["type"] == "VIDEO" for r in data["resources"]) == 5
    assert {u["role"] for u in data["users"]} == {"STUDENT", "ADMIN"}
    assert all(u["email_normalized"].endswith("@example.test") for u in data["users"])
    # Every document is marked with the content set it came from.
    for collection in ("subjects", "topics", "resources", "question_versions", "rubric_versions"):
        assert {d["seed_set"] for d in data[collection]} == {"placeholder"}


def test_ids_are_stable_between_runs() -> None:
    first = {d["_id"] for d in build().documents["question_versions"]}
    second = {d["_id"] for d in build().documents["question_versions"]}
    assert first == second and len(first) == 58
    assert stable_id("topic", "PA-01") == stable_id("topic", "PA-01")


def _copy_fixtures(tmp_path: Path) -> Path:
    target = tmp_path / "fixtures"
    target.mkdir()
    for path in (REPO / "data" / "fixtures").glob("*.json"):
        (target / path.name).write_text(path.read_text())
    return target


def test_unknown_topic_names_the_file_and_key(tmp_path: Path) -> None:
    fixtures = _copy_fixtures(tmp_path)
    path = fixtures / "questions_mcq.json"
    body = json.loads(path.read_text())
    body["questions"][0]["topics"] = ["NOPE-99"]
    path.write_text(json.dumps(body))
    with pytest.raises(FixtureError, match=r"questions_mcq.json MCQ-01: unknown topic 'NOPE-99'"):
        build(fixtures)


def test_invalid_question_is_refused_like_the_api_would(tmp_path: Path) -> None:
    fixtures = _copy_fixtures(tmp_path)
    path = fixtures / "questions_mcq.json"
    body = json.loads(path.read_text())
    body["questions"][1]["correct"] = "Z"  # not one of the options
    path.write_text(json.dumps(body))
    with pytest.raises(FixtureError, match="MCQ-02"):
        build(fixtures)


def test_concept_rubric_outside_the_pilot_is_refused(tmp_path: Path) -> None:
    fixtures = _copy_fixtures(tmp_path)
    path = fixtures / "rubrics.json"
    body = json.loads(path.read_text())
    body["rubrics"][0]["subject"] = "GSA"
    path.write_text(json.dumps(body))
    with pytest.raises(FixtureError, match="rubrics.json PA-DESC-1: concept rubrics"):
        build(fixtures)


def test_invalid_rubric_is_refused_like_the_api_would(tmp_path: Path) -> None:
    fixtures = _copy_fixtures(tmp_path)
    path = fixtures / "rubrics.json"
    body = json.loads(path.read_text())
    body["rubrics"][1]["concepts"] = body["rubrics"][1]["concepts"][:2]
    path.write_text(json.dumps(body))
    with pytest.raises(FixtureError, match="rubrics.json PA-DESC-2: concepts"):
        build(fixtures)


def test_question_must_use_a_rubric_of_its_type(tmp_path: Path) -> None:
    fixtures = _copy_fixtures(tmp_path)
    path = fixtures / "questions_descriptive.json"
    body = json.loads(path.read_text())
    body["questions"][0]["rubric"] = "ESSAY-HUMAN-1"
    path.write_text(json.dumps(body))
    with pytest.raises(FixtureError, match="PA-DESC-1: rubric 'ESSAY-HUMAN-1' is not for"):
        build(fixtures)


def test_real_looking_accounts_are_refused(tmp_path: Path) -> None:
    fixtures = _copy_fixtures(tmp_path)
    path = fixtures / "users.json"
    body = json.loads(path.read_text())
    body["users"][0]["email"] = "someone@gmail.com"
    path.write_text(json.dumps(body))
    with pytest.raises(FixtureError, match="example.test"):
        build(fixtures)


def test_seed_refuses_a_remote_database() -> None:
    with pytest.raises(SystemExit, match="local MongoDB"):
        seed.require_local("mongodb://db.example.com:27017/css_compass")
    seed.require_local("mongodb://localhost:27017/css_compass")
    seed.require_local("mongodb://127.0.0.1/css_compass")


def test_seed_is_repeatable_and_reset_clears_extras(db) -> None:
    assert db.name.endswith("_test")
    seed.seed(db, publish=True)
    first = {name: db[name].count_documents({}) for name in db.list_collection_names()}
    seed.seed(db, publish=True)
    assert {name: db[name].count_documents({}) for name in first} == first

    db.resources.insert_one({"title": "left over", "status": "DRAFT"})
    seed.seed(db, reset=True, confirm_reset=db.name, publish=True)
    assert db.resources.count_documents({"title": "left over"}) == 0
    assert db.resources.count_documents({}) == first["resources"]
    get_client().drop_database(db.name)


def test_available_content_counts_are_filled(db) -> None:
    seed.seed(db, reset=True, confirm_reset=db.name, publish=True)
    pa = db.subjects.find_one({"code": "PA"})
    assert pa["available_content_count"] > 0
    assert db.topics.find_one({"code": "PA-01"})["available_content_count"] > 0


def test_seeded_data_works_through_the_api(db) -> None:
    from app.main import app

    seed.seed(db, reset=True, confirm_reset=db.name, publish=True)
    client = TestClient(app, headers={"Origin": ORIGIN})
    login = client.post(
        "/api/v1/auth/login",
        json={"email": "admin@example.test", "password": seed.DEMO_PASSWORD},
    )
    assert login.status_code == 200
    questions = client.get("/api/v1/admin/questions", params={"page_size": 50}).json()
    assert questions["total"] == 58
    assert {q["status"] for q in questions["items"]} == {"PUBLISHED"}
    materials = client.get("/api/v1/admin/materials", params={"page_size": 50}).json()
    assert materials["total"] == 17
    detail = client.get(f"/api/v1/admin/questions/{questions['items'][0]['id']}")
    assert detail.status_code == 200
    rubrics = client.get("/api/v1/admin/rubrics").json()
    assert rubrics["total"] == 8
    for item in rubrics["items"]:
        assert client.get(f"/api/v1/admin/rubrics/{item['id']}").status_code == 200
    ready = client.get("/api/v1/health/ready")
    assert ready.status_code == 200
    student = TestClient(app, headers={"Origin": ORIGIN})
    ok = student.post(
        "/api/v1/auth/login",
        json={"email": "student1@example.test", "password": seed.DEMO_PASSWORD},
    )
    assert ok.status_code == 200
    get_client().drop_database(db.name)


def test_concept_links_become_stable_resource_ids() -> None:
    """D40: a concept names its notes by key; the rubric stores the notes' stable ids."""
    data = build(publish=True)
    rubric = next(
        r
        for r in data.documents["rubric_versions"]
        if r["_id"] == stable_id("rubric_version", "PA-DESC-1")
    )
    first = rubric["concepts"][0]
    assert first["resource_ids"] == [
        stable_id("resource", "RES-PA-NOTE"),  # placeholder note in these files
        stable_id("resource", "RES-PA-01-NOTE-1"),  # real note from an approved content batch
    ]
    assert "resources" not in first
    # A key that is not in these files is kept with a warning, never silently.
    assert any("'RES-PA-01-NOTE-1'" in w for w in data.warnings)
    assert not any("'RES-PA-NOTE'" in w for w in data.warnings)
    linked = [
        c for r in data.documents["rubric_versions"] for c in r["concepts"] if c["resource_ids"]
    ]
    assert len(linked) == 17


def test_a_concept_may_not_give_both_keys_and_ids(tmp_path: Path) -> None:
    fixtures = _copy_fixtures(tmp_path)
    path = fixtures / "rubrics.json"
    body = json.loads(path.read_text())
    body["rubrics"][0]["concepts"][0]["resource_ids"] = []
    path.write_text(json.dumps(body))
    with pytest.raises(FixtureError, match="not both"):
        build(fixtures)
    body["rubrics"][0]["concepts"][0].pop("resource_ids")
    body["rubrics"][0]["concepts"][0]["resources"] = "RES-PA-NOTE"
    path.write_text(json.dumps(body))
    with pytest.raises(FixtureError, match="list of resource keys"):
        build(fixtures)
