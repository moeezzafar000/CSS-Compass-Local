"""Private PDF storage on local disk. Nothing here is ever exposed as a static path."""

import os
import re
import tempfile
from pathlib import Path

from app.config import get_settings

_KEY = re.compile(r"[0-9a-f]{32}")


def _directory() -> Path:
    directory = get_settings().file_storage_dir
    directory.mkdir(parents=True, exist_ok=True, mode=0o700)
    return directory


def _path(file_key: str) -> Path:
    if not _KEY.fullmatch(file_key):
        raise ValueError("invalid file key")
    return _directory() / f"{file_key}.pdf"


def create_temp() -> tuple[int, Path]:
    """An open, owner-only temp file in the storage folder."""
    descriptor, name = tempfile.mkstemp(dir=_directory(), suffix=".part")
    return descriptor, Path(name)


def commit(temp: Path, file_key: str) -> None:
    os.replace(temp, _path(file_key))


def discard(temp: Path) -> None:
    temp.unlink(missing_ok=True)


def exists(file_key: str) -> bool:
    return _path(file_key).is_file()


def find_path(file_key: str) -> Path | None:
    """Where a stored PDF lives, for streaming it to a signed-in user. None if it is gone."""
    path = _path(file_key)
    return path if path.is_file() else None
