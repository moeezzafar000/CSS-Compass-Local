"""Sources of study resources: every published resource names one (FR-039, M02)."""

from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import sources
from app.schemas.common import FieldIssue
from app.schemas.resources import SourceRef


def require_source(resource: dict[str, Any]) -> None:
    """Refuse to publish a resource whose source does not exist."""
    if sources.find_by_id(resource["source_id"]) is None:
        issue = FieldIssue(path="source_id", issue="unknown_source")
        raise AppError(422, "VALIDATION_FAILED", "The source does not exist.", fields=[issue])


def source_refs(source_ids: set[ObjectId]) -> dict[ObjectId, SourceRef]:
    return {
        row["_id"]: SourceRef(
            id=str(row["_id"]),
            publisher=row["publisher"],
            title=row["title"],
            url=row.get("url"),
            access_date=row["access_date"],
            source_kind=row["source_kind"],
        )
        for row in sources.find_by_ids(source_ids)
    }


def cleared_for_download(source_id: ObjectId) -> bool:
    """A PDF may be handed out only when its source records on what basis we may share it."""
    source = sources.find_by_id(source_id)
    return bool(source and str(source.get("permission_basis") or "").strip())
