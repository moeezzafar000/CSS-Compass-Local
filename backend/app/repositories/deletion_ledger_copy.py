"""The off-database copy of the deletion ledger (A1.3, BR-13, NFR-16): one JSON line per event.

Restoring an older MongoDB backup also restores an older `deletion_ledger`, which knows nothing
of later requests. This append-only file does, so restore replay reads it. It lives outside
MongoDB and outside the private-file folder (setting DELETION_LEDGER_COPY) and must never be
replaced by an older copy. Lines hold ids, times and an event name only: no email, name,
answer text or other personal content.
"""

import json
import os
from pathlib import Path
from typing import Any

from app.config import get_settings

REQUIRED = frozenset({"v", "event", "request_id", "user_id"})


class LedgerCopyDamagedError(Exception):
    """A line other than a torn last line could not be read. Replay must not guess."""


def _path() -> Path:
    path = get_settings().deletion_ledger_copy
    path.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    return path


def append(entry: dict[str, Any]) -> None:
    """Add one line and flush it to disk before returning.

    A torn last line (a crash mid-write) is cut off first: its write never returned, so the
    caller never acknowledged that event, and leaving it would damage the line after it.
    """
    path = _path()
    line = (json.dumps(entry, separators=(", ", ": ")) + "\n").encode("utf-8")
    with path.open("a+b") as handle:
        handle.seek(0)
        content = handle.read()
        if content and not content.endswith(b"\n"):
            handle.truncate(content.rfind(b"\n") + 1)
        handle.write(line)
        handle.flush()
        os.fsync(handle.fileno())


def read_entries() -> list[dict[str, Any]]:
    """Every line, oldest first. A missing file is an empty ledger.

    A torn final line (a crash mid-write, so no newline after it) is skipped: that request was
    never acknowledged. Any other unreadable line raises LedgerCopyDamagedError.
    """
    path = get_settings().deletion_ledger_copy
    if not path.exists():
        return []
    raw = path.read_text(encoding="utf-8")
    lines = raw.split("\n")
    torn_tail = not raw.endswith("\n")
    entries = []
    for number, line in enumerate(lines, start=1):
        if not line.strip():
            continue
        is_tail = number == len(lines)
        try:
            entry = json.loads(line)
            if not isinstance(entry, dict) or not set(entry) >= REQUIRED:
                raise ValueError("missing fields")
        except ValueError as exc:
            if is_tail and torn_tail:
                continue
            raise LedgerCopyDamagedError(f"line {number} of the deletion ledger copy") from exc
        entries.append(entry)
    return entries


def rewrite(entries: list[dict[str, Any]]) -> None:
    """Compaction only, with the API and worker stopped: replace the file in one step."""
    path = _path()
    temp = path.with_suffix(".tmp")
    with temp.open("w", encoding="utf-8") as handle:
        for entry in entries:
            handle.write(json.dumps(entry, separators=(", ", ": ")) + "\n")
        handle.flush()
        os.fsync(handle.fileno())
    os.replace(temp, path)
