"""The one ResourceCard mapper, shared by the admin lists (M10) and recommendations (M04)."""

from typing import Any


def card_fields(document: dict[str, Any]) -> dict[str, Any]:
    """ResourceCard fields from a `resources` document. Never the file key or the body."""
    return {
        "id": str(document["_id"]),
        "type": document["type"],
        "title": document["title"],
        "subject_id": str(document["subject_id"]),
        "topic_ids": [str(value) for value in document["topic_ids"]],
        "year": document.get("year"),
        "author": document.get("author"),
        "source": None,  # M02 owns sources
        "has_file": bool(document.get("file_key")),
        "bookmarked": False,  # bookmarks (M02) do not exist yet
    }
