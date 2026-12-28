"""Tests run against a real MongoDB, always in a database whose name ends in `_test`."""

import os
from collections.abc import Callable, Iterator
from urllib.parse import urlsplit, urlunsplit

import pytest
from fastapi.testclient import TestClient

from app.config import get_settings


def _test_uri(uri: str) -> str:
    parts = urlsplit(uri)
    name = parts.path.lstrip("/") or "css_compass"
    if not name.endswith("_test"):
        name = f"{name}_test"
    return urlunsplit(parts._replace(path=f"/{name}"))


os.environ["MONGODB_URI"] = _test_uri(get_settings().mongodb_uri)
os.environ["ALLOWED_ORIGINS"] = "http://localhost:5173"
get_settings.cache_clear()

from app.db import get_client, get_db  # noqa: E402
from app.main import app  # noqa: E402
from app.repositories import (  # noqa: E402
    attempts,
    audit_events,
    bookmarks,
    consents,
    deletion_ledger,
    evaluations,
    question_versions,
    resources,
    rubric_versions,
    sessions,
    users,
)
from app.services import assistant, auth_service  # noqa: E402

ORIGIN = "http://localhost:5173"
PASSWORD = "correct-horse-battery"
EMAIL = "student1@example.test"


@pytest.fixture(scope="session", autouse=True)
def _drop_test_database() -> Iterator[None]:
    """One throwaway database per run: dropped at the end so test data never piles up."""
    yield
    database = get_db()
    if database.name.endswith("_test"):
        get_client().drop_database(database.name)


@pytest.fixture(autouse=True)
def _reset_limiters() -> None:
    auth_service.login_limiter.clear()
    auth_service.register_limiter.clear()
    assistant.guidance_limiter.clear()


@pytest.fixture(autouse=True)
def storage_dir(tmp_path, monkeypatch) -> Iterator:
    """Uploads go to a throwaway folder, never the developer's real storage."""
    directory = tmp_path / "files"
    if os.name == "nt":
        # The Windows pilot pre-creates the storage root. Keep it outside
        # batch-import fixtures, which treat each child folder as an input.
        directory = tmp_path.with_name(tmp_path.name + "-uploads")
        directory.mkdir(exist_ok=True)
    monkeypatch.setenv("FILE_STORAGE_DIR", str(directory))
    get_settings.cache_clear()
    yield directory
    monkeypatch.undo()
    get_settings.cache_clear()


@pytest.fixture(autouse=True)
def ledger_copy(tmp_path, monkeypatch) -> Iterator:
    """The off-database deletion ledger copy goes to a throwaway file, never the real one."""
    path = tmp_path / "deletion-ledger.jsonl"
    monkeypatch.setenv("DELETION_LEDGER_COPY", str(path))
    get_settings.cache_clear()
    yield path
    monkeypatch.undo()
    get_settings.cache_clear()


@pytest.fixture
def db() -> Iterator:
    get_client.cache_clear()
    database = get_db()
    assert database.name.endswith("_test"), "refusing to wipe a non-test database"
    repositories = (
        attempts,
        evaluations,
        users,
        sessions,
        consents,
        deletion_ledger,
        resources,
        question_versions,
        rubric_versions,
        audit_events,
        bookmarks,
    )
    for repository in repositories:
        # Each repository module is named after its collection.
        database.drop_collection(repository.__name__.rsplit(".", 1)[-1])
        repository.ensure_indexes.cache_clear()
        repository.ensure_indexes()
    yield database


@pytest.fixture
def client(db) -> TestClient:
    return TestClient(app, headers={"Origin": ORIGIN})


@pytest.fixture
def register(client: TestClient) -> Callable:
    def _register(email: str = EMAIL, password: str = PASSWORD, name: str = "Test Student"):
        body = {"email": email, "password": password, "name": name}
        return client.post("/api/v1/auth/register", json=body)

    return _register


@pytest.fixture
def login(client: TestClient) -> Callable:
    def _login(email: str = EMAIL, password: str = PASSWORD):
        return client.post("/api/v1/auth/login", json={"email": email, "password": password})

    return _login


@pytest.fixture
def admin(register: Callable, login: Callable, db) -> dict[str, str]:
    """An admin signed in on `client`; returns the CSRF header."""
    email = "admin@example.test"
    assert register(email=email).status_code == 201
    db.users.update_one({"email_normalized": email}, {"$set": {"role": "ADMIN"}})
    response = login(email=email)
    assert response.status_code == 200
    return {"X-CSRF-Token": response.json()["csrf_token"]}


@pytest.fixture
def signed_in(register: Callable, login: Callable) -> dict[str, str]:
    """Register and log in the default student; returns the CSRF header."""
    assert register().status_code == 201
    response = login()
    assert response.status_code == 200
    return {"X-CSRF-Token": response.json()["csrf_token"]}


@pytest.fixture
def private_result(monkeypatch):
    """Test the actual service computation AND check its public response independently.

    Observe the result in memory without changing what the route returns. Each use
    requires a successful HTTP request, a safe projection and the matching computation.
    """
    from app.services import analytics, recommendation_records

    observed = []

    def observe(module, name):
        original = getattr(module, name)

        def record(*args, **kwargs):
            result = original(*args, **kwargs)
            observed.append(result.model_dump(mode="json"))
            return result

        monkeypatch.setattr(module, name, record)

    observe(recommendation_records, "recommend")
    observe(recommendation_records, "read_record")
    observe(assistant, "guidance")
    observe(analytics, "build_for_user")

    def check(public):
        assert "error" not in public and observed
        internal = observed.pop()
        hidden = {"rule_version", "schema_version", "smoothed_score", "s_rank",
                  "rank", "inputs", "concept_description", "concept_id",
                  "mean_coverage", "config_note", "retrieval", "rule_id", "template_id",
                  "template_version", "similarity", "threshold"}
        if "passages" in internal:
            hidden.update({"start", "end", "revision"})
            assert public["status"] == internal["status"]
            assert [p["excerpt"] for p in public["passages"]] == [
                p["excerpt"] for p in internal["passages"]
            ]
            assert public["guidance"]
        else:
            assert public.keys() == internal.keys() - hidden
            for field in ("items", "concept_reviews", "over_time"):
                if field in public:
                    assert len(public[field]) == len(internal[field])

        def inspect(value):
            if isinstance(value, dict):
                assert not hidden.intersection(value)
                for child in value.values():
                    inspect(child)
            if isinstance(value, list):
                for child in value:
                    inspect(child)

        inspect(public)
        return internal

    return check
