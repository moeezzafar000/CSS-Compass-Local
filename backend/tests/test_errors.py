import pytest
from fastapi.testclient import TestClient

from app.config import get_settings
from app.db import get_client
from app.main import app
from app.repositories import audit_events, question_versions, resources, sessions, users
from tests.conftest import EMAIL, ORIGIN, PASSWORD


def test_error_envelope_shape() -> None:
    response = TestClient(app).get("/api/v1/nowhere")
    assert response.status_code == 404
    error = response.json()["error"]
    assert set(error) == {"code", "message", "retryable", "request_id", "fields"}
    assert error["code"] == "NOT_FOUND"
    assert error["request_id"] == response.headers["X-Request-ID"]


@pytest.fixture
def database_down(monkeypatch):
    monkeypatch.setenv("MONGODB_URI", "mongodb://127.0.0.1:1/css_compass_test")
    for cached in (get_settings, get_client, users.ensure_indexes, sessions.ensure_indexes):
        cached.cache_clear()
    yield
    monkeypatch.undo()
    for cached in (get_settings, get_client):
        cached.cache_clear()


def test_database_down_is_503_not_a_fake_result(database_down) -> None:
    body = {"email": EMAIL, "password": PASSWORD}
    response = TestClient(app).post("/api/v1/auth/login", json=body, headers={"Origin": ORIGIN})
    assert response.status_code == 503
    error = response.json()["error"]
    assert (error["code"], error["retryable"]) == ("DEPENDENCY_UNAVAILABLE", True)


def test_api_starts_while_database_is_down(database_down) -> None:
    with TestClient(app) as client:
        assert client.get("/api/v1/health/live").status_code == 200


def test_startup_creates_indexes(db) -> None:
    for repository in (users, sessions, resources, question_versions, audit_events):
        repository.ensure_indexes.cache_clear()
    for name in ("users", "sessions", "resources", "question_versions", "audit_events"):
        db.drop_collection(name)
    with TestClient(app):
        pass
    user_indexes = db.users.index_information()
    assert user_indexes["email_normalized_1"]["unique"] is True
    assert "status_1_role_1" in user_indexes
    session_indexes = db.sessions.index_information()
    assert session_indexes["token_hash_1"]["unique"] is True
    assert session_indexes["expires_at_1"]["expireAfterSeconds"] == 0
    assert "user_id_1" in session_indexes
    resource_indexes = db.resources.index_information()
    question_indexes = db.question_versions.index_information()
    assert question_indexes["question_id_1_version_1"]["unique"] is True
    assert {"status_1_subject_id_1_type_1", "topic_ids_1_status_1"} <= set(question_indexes)
    audit_indexes = db.audit_events.index_information()
    assert "entity_id_1_at_-1" in audit_indexes
    assert audit_indexes["at_1"]["expireAfterSeconds"] == 15_552_000
    assert {"resources_text_v3", "status_1_subject_id_1_type_1", "topic_ids_1_status_1"} <= set(
        resource_indexes
    )
