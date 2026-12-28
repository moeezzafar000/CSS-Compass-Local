"""NFR-14 (A1.21): routine logs hold no password, session token, CSRF token, email or answer.

Every log record the app writes at any level is captured while seeded private values pass
through sign-up, sign-in, failed sign-in, validation errors, answer saves, submission,
marking by the worker, an unexpected error and sign-out. Synthetic values only.
"""

import logging
import secrets

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services import assessment_engine
from scripts.nfr_checks import logscan
from tests.conftest import ORIGIN
from tests.factories.learning import SUBJECT, make_subject
from tests.factories.practice import make_question

AUTH = "/api/v1/auth"


@pytest.fixture(autouse=True)
def _catalogue(db) -> None:
    for name in ("subjects", "topics", "worker_state"):
        db.drop_collection(name)
    make_subject(db)


def _all_text(caplog: pytest.LogCaptureFixture) -> str:
    lines = []
    for record in caplog.records:
        lines.append(f"{record.name} {record.levelname} {record.getMessage()}")
        if record.exc_info:
            lines.append(logging.Formatter().formatException(record.exc_info))
    return "\n".join(lines)


def test_seeded_private_values_never_reach_the_logs(client, db, caplog, monkeypatch) -> None:
    caplog.set_level(logging.INFO)  # routine logs: the level the app runs at
    email = f"private.{secrets.token_hex(4)}@example.test"
    password = secrets.token_urlsafe(16)
    wrong = secrets.token_urlsafe(16)
    marker = "ANS" + secrets.token_hex(8)
    answer = f"{marker} the federal structure divides powers between the centre and provinces"
    seeded = {password: "password", wrong: "password", email: "email", marker: "answer"}

    body = {"email": email, "password": password, "name": "Private Student"}
    assert client.post(f"{AUTH}/register", json=body).status_code == 201
    assert client.post(f"{AUTH}/register", json=body).status_code == 409  # duplicate
    bad = {"email": "not-an-email", "password": password, "name": "x"}
    assert client.post(f"{AUTH}/register", json=bad).status_code == 422
    short = {"email": email, "password": "", "name": "x"}
    assert client.post(f"{AUTH}/login", json=short).status_code == 422
    assert client.post(f"{AUTH}/login", json={"email": email, "password": wrong}).status_code == 401
    login = client.post(f"{AUTH}/login", json={"email": email, "password": password})
    assert login.status_code == 200
    token = client.cookies.get("session")
    csrf = client.get(f"{AUTH}/csrf").json()["csrf_token"]
    seeded[token] = "session token"
    seeded[csrf] = "csrf token"
    headers = {"X-CSRF-Token": csrf}

    question = make_question(db, 1, "DESCRIPTIVE", word_limit=None)
    mcq = make_question(db, 2)
    start = {"mode": "QUESTION_BANK", "subject_id": SUBJECT, "question_ids": [question, mcq]}
    attempt = client.post("/api/v1/attempts", json=start, headers=headers).json()
    url = f"/api/v1/attempts/{attempt['id']}/responses/{question}"
    saved = client.put(url, json={"answer_text": answer, "expected_revision": 0}, headers=headers)
    assert saved.status_code == 200
    stale = client.put(url, json={"answer_text": answer, "expected_revision": 0}, headers=headers)
    assert stale.status_code == 409
    no_csrf = client.put(url, json={"answer_text": answer, "expected_revision": 1})
    assert no_csrf.status_code == 403
    submitted = client.post(f"/api/v1/attempts/{attempt['id']}/submit", headers=headers)
    assert submitted.status_code == 202
    assessment_engine.run_cycle()
    assert client.get(f"/api/v1/attempts/{attempt['id']}/results").status_code == 200

    def broken(*args, **kwargs):  # an unexpected error while a student is signed in
        raise RuntimeError("boom")

    monkeypatch.setattr("app.services.user_service.to_me", broken)
    quiet = TestClient(app, headers={"Origin": ORIGIN}, raise_server_exceptions=False)
    quiet.cookies.set("session", token)
    assert quiet.get("/api/v1/me").status_code == 500
    monkeypatch.undo()
    forged = TestClient(app, headers={"Origin": ORIGIN})
    forged.cookies.set("session", "x" * 43)
    assert forged.get("/api/v1/me").status_code == 401  # a forged token
    assert client.post(f"{AUTH}/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/me").status_code == 401  # a revoked token

    text = _all_text(caplog)
    assert caplog.records, "nothing was logged, so the check proves nothing"
    assert logscan.scan({"app": text}, seeded) == []
