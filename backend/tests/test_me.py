import pytest

URL = "/api/v1/me"


def test_get_me_returns_profile_with_empty_preferences(client, signed_in) -> None:
    response = client.get(URL)
    assert response.status_code == 200
    body = response.json()
    assert body["role"] == "STUDENT"
    assert body["preferences"] == {"target_exam_year": None, "optional_subjects": []}
    assert "password_hash" not in body


def test_get_me_without_a_session_is_401(client) -> None:
    assert client.get(URL).status_code == 401


def test_patch_me_updates_name_and_preferences(client, signed_in) -> None:
    preferences = {"target_exam_year": 2027, "optional_subjects": ["International Relations"]}
    response = client.patch(
        URL, json={"name": "New Name", "preferences": preferences}, headers=signed_in
    )
    assert response.status_code == 200
    assert response.json()["name"] == "New Name"
    assert response.json()["preferences"] == preferences
    assert client.get(URL).json() == response.json()


def test_patch_me_leaves_omitted_fields_alone(client, signed_in) -> None:
    client.patch(URL, json={"preferences": {"target_exam_year": 2027}}, headers=signed_in)
    body = client.patch(URL, json={"name": "Only Name"}, headers=signed_in).json()
    assert body["preferences"]["target_exam_year"] == 2027
    assert client.patch(URL, json={}, headers=signed_in).json() == body


@pytest.mark.parametrize(
    "body",
    [
        {"role": "ADMIN"},
        {"status": "INACTIVE"},
        {"email": "new@example.test"},
        {"reviewer_capability": True},
        {"user_id": "0" * 24},
        {"name": None},
        {"preferences": None},
        {"preferences": {"score": 100}},
    ],
)
def test_patch_me_rejects_forbidden_changes(client, signed_in, db, body) -> None:
    before = db.users.find_one()
    response = client.patch(URL, json=body, headers=signed_in)
    assert response.status_code == 422
    assert response.json()["error"]["fields"]
    assert db.users.find_one() == before


def test_patch_me_needs_csrf(client, signed_in) -> None:
    response = client.patch(URL, json={"name": "Nope"})
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"
