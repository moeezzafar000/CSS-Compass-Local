import pytest

URL = "/api/v1/auth/logout"


def test_logout_revokes_the_session(client, signed_in, db) -> None:
    token = client.cookies["session"]
    response = client.post(URL, headers=signed_in)
    assert response.status_code == 204
    assert db.sessions.find_one()["revoked_at"] is not None
    # Replaying the old cookie must not work.
    client.cookies.set("session", token)
    after = client.get("/api/v1/me")
    assert after.status_code == 401
    assert after.json()["error"]["code"] == "UNAUTHENTICATED"


@pytest.mark.parametrize(
    "headers",
    [{}, {"X-CSRF-Token": "wrong"}],
    ids=["missing", "wrong"],
)
def test_logout_needs_the_csrf_token(client, signed_in, db, headers) -> None:
    response = client.post(URL, headers=headers)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"
    assert db.sessions.find_one()["revoked_at"] is None


def test_logout_rejects_a_foreign_origin(client, signed_in) -> None:
    response = client.post(URL, headers={**signed_in, "Origin": "https://evil.example"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_logout_needs_an_origin_or_referer(client, signed_in) -> None:
    del client.headers["Origin"]
    assert client.post(URL, headers=signed_in).status_code == 403
    referer = {**signed_in, "Referer": "http://localhost:5173/settings"}
    assert client.post(URL, headers=referer).status_code == 204


def test_logout_without_a_session_is_401(client) -> None:
    assert client.post(URL).status_code == 401
