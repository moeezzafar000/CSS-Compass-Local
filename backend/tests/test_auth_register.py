import pytest

from tests.conftest import EMAIL, PASSWORD

URL = "/api/v1/auth/register"


def test_register_creates_active_student(register, db) -> None:
    response = register(email="  Student1@Example.TEST ")
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {
        "id",
        "email",
        "name",
        "role",
        "status",
        "reviewer_capability",
        "created_at",
    }
    assert body["email"] == EMAIL
    assert (body["role"], body["status"], body["reviewer_capability"]) == (
        "STUDENT",
        "ACTIVE",
        False,
    )
    stored = db.users.find_one({"email_normalized": EMAIL})
    assert stored["password_hash"].startswith("$argon2id$")
    assert PASSWORD not in str(stored)


def test_duplicate_email_is_409_regardless_of_case(register, db) -> None:
    assert register().status_code == 201
    response = register(email=EMAIL.upper())
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "EMAIL_TAKEN"
    assert db.users.count_documents({}) == 1


@pytest.mark.parametrize(
    ("override", "path"),
    [
        ({"password": "tiny-pw"}, "password"),
        ({"password": "x" * 129}, "password"),
        ({"name": "   "}, "name"),
        ({"name": "x" * 81}, "name"),
        ({"email": "not-an-email"}, "email"),
        ({"role": "ADMIN"}, "role"),
        ({"status": "ACTIVE"}, "status"),
        ({"reviewer_capability": True}, "reviewer_capability"),
    ],
)
def test_invalid_or_server_owned_fields_are_422(client, db, override, path) -> None:
    body = {"email": EMAIL, "password": PASSWORD, "name": "Test", **override}
    response = client.post(URL, json=body)
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_FAILED"
    assert [f["path"] for f in error["fields"]] == [path]
    assert body["password"] not in response.text
    assert db.users.count_documents({}) == 0


def test_foreign_origin_is_rejected(client, db) -> None:
    body = {"email": EMAIL, "password": PASSWORD, "name": "Test"}
    response = client.post(URL, json=body, headers={"Origin": "https://evil.example"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"


def test_register_is_rate_limited(register) -> None:
    for i in range(10):
        assert register(email=f"user{i}@example.test").status_code == 201
    response = register(email="one-too-many@example.test")
    assert response.status_code == 429
    assert int(response.headers["Retry-After"]) > 0
