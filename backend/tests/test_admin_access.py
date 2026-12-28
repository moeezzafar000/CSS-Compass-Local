"""Every M10 and M05 admin route: admins only, and state changes need CSRF."""

import pytest

ID = "0" * 24
ROUTES = [
    ("POST", "/api/v1/admin/files", {"files": {"file": ("a.pdf", b"%PDF-1.7")}}),
    ("GET", "/api/v1/admin/materials", {}),
    ("GET", f"/api/v1/admin/materials/{ID}", {}),
    ("DELETE", f"/api/v1/admin/materials/{ID}", {"json": {}}),
    ("POST", "/api/v1/admin/materials", {"json": {}}),
    ("PATCH", f"/api/v1/admin/materials/{ID}", {"json": {}}),
    ("GET", "/api/v1/admin/questions", {}),
    ("GET", f"/api/v1/admin/questions/{ID}", {}),
    ("POST", "/api/v1/admin/questions", {"json": {}}),
    ("PATCH", f"/api/v1/admin/questions/{ID}", {"json": {}}),
    ("GET", "/api/v1/admin/rubrics", {}),
    ("GET", f"/api/v1/admin/rubrics/{ID}", {}),
    ("POST", "/api/v1/admin/rubrics", {"json": {}}),
    ("PATCH", f"/api/v1/admin/rubrics/{ID}", {"json": {}}),
    ("POST", f"/api/v1/admin/content/resource/{ID}/review", {"json": {}}),
    ("GET", "/api/v1/admin/sources", {}),
    ("GET", "/api/v1/admin/users", {}),
    ("PATCH", f"/api/v1/admin/users/{ID}/status", {"json": {"status": "INACTIVE"}}),
]
IDS = [f"{method} {url}" for method, url, _ in ROUTES]
WRITES = [route for route in ROUTES if route[0] != "GET"]
WRITE_IDS = [f"{method} {url}" for method, url, _ in WRITES]


@pytest.mark.parametrize(("method", "url", "kwargs"), ROUTES, ids=IDS)
def test_no_session_is_401(client, method, url, kwargs) -> None:
    assert client.request(method, url, **kwargs).status_code == 401


@pytest.mark.parametrize(("method", "url", "kwargs"), ROUTES, ids=IDS)
def test_student_is_403(client, signed_in, method, url, kwargs) -> None:
    response = client.request(method, url, headers=signed_in, **kwargs)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.parametrize(("method", "url", "kwargs"), WRITES, ids=WRITE_IDS)
def test_admin_without_csrf_is_403(client, admin, method, url, kwargs) -> None:
    response = client.request(method, url, **kwargs)
    assert response.status_code == 403
    assert response.json()["error"]["code"] == "CSRF_FAILED"
