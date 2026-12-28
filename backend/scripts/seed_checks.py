"""Reading the import files and the field lists they may use. No database access here.

Every file is read as UTF-8 with or without a byte-order mark (Excel's "CSV UTF-8" adds one).
A JSON object that repeats a field is refused, because the second value would silently win.
"""

import csv
import json
from pathlib import Path
from typing import Any

SETS = ("placeholder", "real")
SOURCE_COLUMNS = (
    "key",
    "publisher",
    "title",
    "url",
    "access_date",
    "permission_basis",
    "source_kind",
)

# Fields each kind of record may carry. Anything else is an error, not a silent drop.
USER_FIELDS = {"email", "name", "role", "reviewer_capability"}
SUBJECT_FIELDS = {"code", "name", "group", "display_order", "topics"}
TOPIC_FIELDS = {"code", "name", "display_order"}
RESOURCE_FIELDS = {
    "key",
    "type",
    "title",
    "subject",
    "topics",
    "source",
    "year",
    "body_markdown",
    "video_url",
    "canonical_url",
    "author",  # A1.15
    "chapters",  # A1.15, BOOK only
}
LECTURE_FIELDS = {
    "key",
    "title",
    "subject",
    "topics",
    "source",
    "video_url",
    "channel",
    "duration_min",
}
_QUESTION_BASE = {"key", "type", "subject", "topics", "source", "prompt", "max_mark", "past_paper"}
QUESTION_FIELDS = {
    "MCQ": _QUESTION_BASE | {"options", "correct", "explanation"},
    "SHORT": _QUESTION_BASE | {"accepted_answers", "tolerance"},
    "WRITTEN": _QUESTION_BASE | {"rubric", "word_limit"},
    "PRACTICE": _QUESTION_BASE | {"practice_only", "based_on", "word_limit"},
}


class FixtureError(Exception):
    """An import file is wrong. `problems` has one line per mistake, naming file and key."""

    def __init__(self, message: str, problems: list[str] | None = None) -> None:
        super().__init__(message)
        self.problems = problems if problems is not None else [message]


def _no_repeated_fields(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    seen: dict[str, Any] = {}
    for name, value in pairs:
        if name in seen:
            raise ValueError(f"the field '{name}' appears twice in one object")
        seen[name] = value
    return seen


def read_json(path: Path) -> dict[str, Any]:
    try:
        body = json.loads(
            path.read_text(encoding="utf-8-sig"), object_pairs_hook=_no_repeated_fields
        )
    except (OSError, ValueError) as exc:  # JSONDecodeError and UnicodeDecodeError are ValueErrors
        raise FixtureError(f"{path.name}: cannot read ({exc})") from exc
    if not isinstance(body, dict):
        raise FixtureError(f"{path.name}: must hold one JSON object")
    return body


def items(body: dict[str, Any], name: str, field: str) -> list[dict[str, Any]]:
    """The list of records under `field`; a missing or malformed list names the file."""
    found = body.get(field)
    if not isinstance(found, list) or not all(isinstance(i, dict) for i in found):
        raise FixtureError(f"{name}: '{field}' must be a list of objects")
    return found


def set_name(body: dict[str, Any], name: str) -> str:
    meta = body.get("_meta")
    value = meta.get("set") if isinstance(meta, dict) else None
    if value not in SETS:
        raise FixtureError(f"{name}: _meta.set must be one of {', '.join(SETS)} (found {value!r})")
    return str(value)


def read_sources(path: Path) -> list[dict[str, str]]:
    """The sources CSV as rows of text, each with a `_row` line number. Header names are checked."""
    try:
        with path.open(newline="", encoding="utf-8-sig") as handle:
            reader = csv.reader(handle)
            table = list(reader)
    except (OSError, UnicodeDecodeError, csv.Error) as exc:
        raise FixtureError(f"{path.name}: cannot read ({exc})") from exc
    if not table:
        raise FixtureError(f"{path.name}: the file is empty")
    header = [cell.strip() for cell in table[0]]
    missing = [column for column in SOURCE_COLUMNS if column not in header]
    if missing:
        raise FixtureError(f"{path.name}: missing column(s) {', '.join(missing)}")
    unknown = [column for column in header if column not in SOURCE_COLUMNS]
    if unknown:
        raise FixtureError(f"{path.name}: unknown column(s) {', '.join(unknown)}")
    rows: list[dict[str, str]] = []
    problems: list[str] = []
    for number, cells in enumerate(table[1:], start=2):
        if not any(cell.strip() for cell in cells):
            continue  # a blank line
        if len(cells) != len(header):
            problems.append(
                f"{path.name} row {number}: has {len(cells)} cells, expected {len(header)}"
            )
            continue
        rows.append(
            {**{h: c.strip() for h, c in zip(header, cells, strict=True)}, "_row": str(number)}
        )
    if problems:
        raise FixtureError(f"{path.name}: malformed rows", problems)
    return rows
