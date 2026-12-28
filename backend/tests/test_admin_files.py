import hashlib
import os
import stat

import pytest
from fastapi.routing import Mount

from app.main import app
from app.services import file_service

URL = "/api/v1/admin/files"
PDF = b"%PDF-1.7\n% synthetic test file\n%%EOF\n"


def upload(client, headers, content=PDF, name="notes.pdf"):
    return client.post(URL, files={"file": (name, content, "application/pdf")}, headers=headers)


def stored(storage_dir) -> list:
    return sorted(storage_dir.glob("*")) if storage_dir.exists() else []


def test_upload_stores_the_pdf_privately(client, admin, storage_dir) -> None:
    response = upload(client, admin)
    assert response.status_code == 201
    body = response.json()
    assert set(body) == {"file_key", "size_bytes", "sha256", "text_chars"}
    assert body["size_bytes"] == len(PDF)
    assert body["sha256"] == hashlib.sha256(PDF).hexdigest()
    [path] = stored(storage_dir)
    assert path.name == f"{body['file_key']}.pdf"
    assert path.read_bytes() == PDF
    assert str(storage_dir) not in response.text
    if os.name == "posix":
        assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_same_content_gets_a_new_unguessable_key(client, admin) -> None:
    assert upload(client, admin).json()["file_key"] != upload(client, admin).json()["file_key"]


@pytest.mark.parametrize("content", [b"<html>not a pdf</html>", b"", b" %PDF-1.7"])
def test_non_pdf_is_rejected_whatever_its_name(client, admin, storage_dir, content) -> None:
    response = upload(client, admin, content)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "UNSUPPORTED_TYPE"
    assert stored(storage_dir) == []


@pytest.mark.parametrize("extra", [1, 128 * 1024], ids=["file-check", "header-check"])
def test_over_10_mib_is_rejected(client, admin, storage_dir, extra) -> None:
    content = PDF + b"0" * (file_service.MAX_FILE_BYTES - len(PDF) + extra)
    response = upload(client, admin, content)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "LIMIT_EXCEEDED"
    assert response.json()["error"]["request_id"] == response.headers["X-Request-ID"]
    assert stored(storage_dir) == []


def test_exactly_10_mib_is_accepted(client, admin) -> None:
    content = PDF + b"0" * (file_service.MAX_FILE_BYTES - len(PDF))
    assert upload(client, admin, content).status_code == 201


def test_upload_without_content_length_is_rejected(client, admin) -> None:
    chunked = (part for part in [b"x"])
    response = client.post(URL, content=chunked, headers=admin)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "LIMIT_EXCEEDED"


def test_missing_file_field_is_422(client, admin) -> None:
    response = client.post(URL, files={"other": ("a.pdf", PDF)}, headers=admin)
    assert response.status_code == 422
    assert response.json()["error"]["fields"][0]["path"] == "file"


def test_nothing_serves_the_stored_file(client, admin) -> None:
    key = upload(client, admin).json()["file_key"]
    assert not [route for route in app.routes if isinstance(route, Mount)]
    for url in (f"{URL}/{key}", f"/storage/files/{key}.pdf", f"/files/{key}.pdf"):
        assert client.get(url).status_code in (404, 405)


def test_limit_is_10_mib() -> None:
    assert file_service.MAX_FILE_BYTES == 10 * 1024 * 1024


@pytest.mark.parametrize("name", ["tool.exe", "notes.pdf.exe", "notes", "", "../../etc/passwd"])
def test_non_pdf_file_name_is_rejected_even_with_a_pdf_signature(
    client, admin, storage_dir, name
) -> None:
    response = upload(client, admin, name=name)
    assert response.status_code == 422
    assert stored(storage_dir) == []


@pytest.mark.parametrize("name", ["NOTES.PDF", "../../x/notes.pdf"])
def test_pdf_extension_is_accepted_and_the_name_is_not_used_as_a_path(
    client, admin, storage_dir, name
) -> None:
    response = upload(client, admin, name=name)
    assert response.status_code == 201
    [path] = stored(storage_dir)
    assert path.name == f"{response.json()['file_key']}.pdf"
