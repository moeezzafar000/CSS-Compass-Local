"""Lookup and conflict rules shared by every kind of reviewable content."""

from typing import Any, Protocol

from bson import ObjectId

from app.errors import AppError


class ContentRepository(Protocol):
    def find_by_id(self, document_id: ObjectId) -> dict[str, Any] | None: ...


def not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "The item was not found.")


def parse_id(value: str) -> ObjectId:
    if not ObjectId.is_valid(value):
        raise not_found()
    return ObjectId(value)


def load_current(
    repository: ContentRepository,
    document_id: ObjectId,
    expected_revision: int,
    allowed_statuses: frozenset[str],
) -> dict[str, Any]:
    """Return the document, or raise the 404 / 409 that explains why it cannot change."""
    document = repository.find_by_id(document_id)
    if document is None:
        raise not_found()
    if document["revision"] != expected_revision:
        raise AppError(409, "REVISION_CONFLICT", "Someone else changed this item. Reload it.")
    if document["status"] not in allowed_statuses:
        raise AppError(
            409, "INVALID_TRANSITION", f"Not allowed while the item is {document['status']}."
        )
    return document


def superseded(kind: str = "question") -> AppError:
    return AppError(409, "REVISION_CONFLICT", f"A newer version of this {kind} exists.")
