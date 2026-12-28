"""API-53 GET /health/ready."""

from fastapi.testclient import TestClient
from pymongo.errors import ServerSelectionTimeoutError

from app.repositories import worker_state
from app.services import readiness

URL = "/api/v1/health/ready"


def test_ready_needs_a_session(client: TestClient) -> None:
    assert client.get(URL).status_code == 401


def test_ready_is_admin_only(client: TestClient, signed_in) -> None:
    assert client.get(URL).status_code == 403


def test_ready_reports_mongodb_model_and_worker(client: TestClient, admin) -> None:
    body = client.get(URL).json()
    assert client.get(URL).status_code == 200
    assert body["mongodb"] == "ok"
    assert body["mongodb_version"].count(".") >= 1
    assert body["semantic_model"] == "disabled"
    assert body["worker_heartbeat_at"] is None  # no worker has run yet

    readiness.record_worker_heartbeat()
    assert client.get(URL).json()["worker_heartbeat_at"] is not None


def test_ready_answers_503_with_the_failing_part_marked_down(
    client: TestClient, admin, monkeypatch
) -> None:
    def broken() -> str:
        raise ServerSelectionTimeoutError("no server")

    monkeypatch.setattr(worker_state, "mongodb_version", broken)
    response = client.get(URL)
    assert response.status_code == 503
    assert response.json()["mongodb"] == "down"
    assert response.json()["mongodb_version"] is None


def test_enabled_semantic_model_is_down_when_the_library_is_missing(
    client: TestClient, admin, monkeypatch
) -> None:
    monkeypatch.setenv("SEMANTIC_MODEL_ENABLED", "true")
    from app.config import get_settings

    get_settings.cache_clear()
    monkeypatch.setattr(readiness.importlib.util, "find_spec", lambda name: None)
    response = client.get(URL)
    get_settings.cache_clear()
    assert response.status_code == 503
    assert response.json()["semantic_model"] == "down"
