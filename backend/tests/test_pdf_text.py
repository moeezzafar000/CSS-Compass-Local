"""M02: text read from uploaded PDFs reaches search and the assistant's data (decision D45)."""

import pytest
from bson import ObjectId

from app.repositories import resource_chunks
from app.services import pdf_text, retrieval
from tests.m08_samples import BagOfWordsEncoder, resource
from tests.pdf_samples import pdf_with_text, pdf_without_text

SENTENCE = "The Lahore Resolution was adopted in March 1940 and asked for independent states."
UPLOAD = "/api/v1/admin/files"


def upload(client, admin, content: bytes):
    return client.post(UPLOAD, files={"file": ("a.pdf", content)}, headers=admin)


def test_text_is_read_from_a_pdf(tmp_path) -> None:
    path = tmp_path / "a.pdf"
    path.write_bytes(pdf_with_text(SENTENCE, "Second page keeps going with more words here."))
    text = pdf_text.extract_text(path)
    assert SENTENCE in text and "Second page" in text


@pytest.mark.parametrize("content", [pdf_without_text(), b"%PDF-1.7", b"%PDF-1.4\nbroken\n%%EOF"])
def test_a_scan_or_a_broken_file_gives_no_text(tmp_path, content) -> None:
    path = tmp_path / "a.pdf"
    path.write_bytes(content)
    assert pdf_text.extract_text(path) == ""


def test_clean_keeps_paragraphs_and_drops_runs_of_spaces() -> None:
    assert pdf_text.clean("a   b \u00a0 c\r\n\n\n\n\nd ") == "a b c\n\nd"


def test_upload_reports_how_much_text_was_found(client, admin, storage_dir) -> None:
    stored = upload(client, admin, pdf_with_text(SENTENCE)).json()
    assert stored["text_chars"] > 40
    assert [p.suffix for p in storage_dir.iterdir()] == [".pdf"]  # nothing extra to back up


def test_upload_of_a_scan_still_succeeds_without_text(client, admin) -> None:
    response = upload(client, admin, pdf_without_text())
    assert response.status_code == 201
    stored = response.json()
    assert stored["text_chars"] == 0


def test_an_attached_pdf_text_is_saved_on_the_resource(client, admin, db) -> None:
    from tests.test_admin_materials import create

    key = upload(client, admin, pdf_with_text(SENTENCE)).json()["file_key"]
    resource_id = create(client, admin, type="BOOK", body_markdown=None, file_key=key).json()["id"]
    stored = db.resources.find_one({"_id": ObjectId(resource_id)})
    assert SENTENCE in stored["file_text"]


def test_a_client_cannot_send_file_text(client, admin) -> None:
    from tests.test_admin_materials import create

    assert create(client, admin, file_text="made up").status_code == 422


# Retrieval ----------------------------------------------------------------------------------


@pytest.fixture
def chunks_db(db):
    db.drop_collection("resource_chunks")
    db.drop_collection("sources")
    resource_chunks.ensure_indexes.cache_clear()
    resource_chunks.ensure_indexes()
    return db


def _source(db, permission: str | None) -> None:
    db.sources.insert_one({"_id": ObjectId("e" * 24), "permission_basis": permission})


def test_pdf_text_is_indexed_when_the_source_is_cleared(chunks_db) -> None:
    _source(chunks_db, "Publisher licence")
    rid = resource(chunks_db, 1, None, type="BOOK", file_text=SENTENCE)
    encoder = BagOfWordsEncoder()
    assert retrieval.sync(encoder).indexed == [str(rid)]
    result = retrieval.search("Lahore Resolution 1940", encoder=encoder)
    assert [h.resource_id for h in result.hits] == [str(rid)]
    assert result.hits[0].field == "file"


def test_pdf_text_is_not_quoted_when_the_source_has_no_permission(chunks_db) -> None:
    _source(chunks_db, None)
    resource(chunks_db, 1, None, type="BOOK", file_text=SENTENCE)
    encoder = BagOfWordsEncoder()
    retrieval.sync(encoder)
    assert resource_chunks._chunks().count_documents({}) == 0
    assert retrieval.search("Lahore Resolution 1940", encoder=encoder).hits == []


def test_permission_removed_later_hides_already_indexed_pdf_text(chunks_db) -> None:
    _source(chunks_db, "Licence")
    resource(chunks_db, 1, None, type="BOOK", file_text=SENTENCE)
    encoder = BagOfWordsEncoder()
    retrieval.sync(encoder)
    chunks_db.sources.update_one({}, {"$set": {"permission_basis": ""}})
    assert retrieval.search("Lahore Resolution 1940", encoder=encoder).hits == []


def test_a_note_and_its_pdf_both_keep_their_own_offsets(chunks_db) -> None:
    _source(chunks_db, "Licence")
    note = "The Indus river floods every monsoon season."
    resource(chunks_db, 1, note, file_text=SENTENCE)
    encoder = BagOfWordsEncoder()
    retrieval.sync(encoder)
    body_hit = retrieval.search("Indus river floods", encoder=encoder).hits[0]
    assert (body_hit.field, body_hit.excerpt) == ("body", note)
    file_hit = retrieval.search("Lahore Resolution 1940", encoder=encoder).hits[0]
    assert file_hit.field == "file" and SENTENCE[file_hit.start : file_hit.end] == file_hit.excerpt
