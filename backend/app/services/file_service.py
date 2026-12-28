"""API-28: accept a PDF into private storage (M10)."""

import hashlib
import os
import uuid
from typing import BinaryIO

from app.errors import AppError
from app.repositories import private_files
from app.schemas.files import FileStored
from app.services import pdf_text

MAX_FILE_BYTES = 10 * 1024 * 1024  # SRS FR-054: 10 MiB
_CHUNK = 64 * 1024
_PDF_MAGIC = b"%PDF-"


def too_large() -> AppError:
    return AppError(422, "LIMIT_EXCEEDED", "The PDF must be 10 MiB or smaller.")


def _copy_pdf(source: BinaryIO, target: BinaryIO) -> tuple[int, str]:
    digest, size = hashlib.sha256(), 0
    chunk = source.read(_CHUNK)
    if not chunk.startswith(_PDF_MAGIC):
        raise AppError(422, "UNSUPPORTED_TYPE", "Only PDF files are accepted.")
    while chunk:
        size += len(chunk)
        if size > MAX_FILE_BYTES:
            raise too_large()
        digest.update(chunk)
        target.write(chunk)
        chunk = source.read(_CHUNK)
    return size, digest.hexdigest()


def require_pdf_name(filename: str | None) -> None:
    """FR-054: the extension must be .pdf. The name is only checked, never stored."""
    if not filename or not filename.lower().endswith(".pdf"):
        raise AppError(422, "UNSUPPORTED_TYPE", "Only PDF files are accepted.")


def store_pdf(source: BinaryIO, filename: str | None = None) -> FileStored:
    """Check the extension and the content itself (not the MIME type), then keep it.

    The client's file name is never used for the stored path: the key is generated.
    """
    require_pdf_name(filename)
    descriptor, temp = private_files.create_temp()
    try:
        with os.fdopen(descriptor, "wb") as target:
            size, sha256 = _copy_pdf(source, target)
        file_key = uuid.uuid4().hex
        private_files.commit(temp, file_key)
    finally:
        private_files.discard(temp)  # no-op once committed
    return FileStored(
        file_key=file_key,
        size_bytes=size,
        sha256=sha256,
        text_chars=len(file_text(file_key) or ""),
    )


def file_text(file_key: str | None) -> str | None:
    """The text layer of a stored PDF ("" read as None): nothing is kept beside the file, so a
    backup or a demo reset has nothing extra to carry or clear."""
    path = private_files.find_path(file_key) if file_key else None
    return (pdf_text.extract_text(path) or None) if path else None


def file_exists(file_key: str) -> bool:
    return private_files.exists(file_key)
