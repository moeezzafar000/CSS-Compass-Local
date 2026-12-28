"""Optional, loopback-only access to this computer's hash-pinned study copies."""

import hashlib
import json
import os
from functools import lru_cache
from pathlib import Path

from app.config import get_settings
from app.repositories import subjects


@lru_cache
def manifest():
    path = Path(__file__).resolve().parents[3] / "data/paper-candidates.json"
    return {(r["subject"], r["year"]): r for r in json.loads(path.read_text(encoding="utf-8"))}


def read(document):
    if document.get("type") != "PAPER" or not document.get("paper_tags"):
        return None
    subject = subjects.find_by_id(document["subject_id"])
    entry = manifest().get((subject["code"], document["year"])) if subject else None
    if not entry or not (document.get("canonical_url") or "").endswith(
        "/" + entry["file"].removeprefix("fpsc_")
    ):
        return None
    return pinned(entry)


@lru_cache
def references():
    path = Path(__file__).resolve().parents[3] / "data/catalogue/reading-files.json"
    return json.loads(path.read_text(encoding="utf-8"))


def pinned(entry):
    folder = os.environ.get("COMPASS_LOCAL_PAPERS")
    if not folder:
        return None
    if get_settings().mongodb_uri not in {
        "mongodb://127.0.0.1:27017/css_compass_moeez_pilot",
        "mongodb://127.0.0.1:27129/css_compass_fyp_local",
    } and not (os.environ.get("COMPASS_REHEARSAL") == "1"
               and get_settings().mongodb_uri.startswith("mongodb://127.0.0.1:")
               and get_settings().mongodb_uri.endswith("/compass_test")):
        return None
    try:
        candidate = Path(folder) / entry["file"]
        if entry["file"] == "syllabus.pdf" and not candidate.exists():
            if not os.environ.get("COMPASS_SYLLABUS"):
                return None
            candidate = Path(os.environ["COMPASS_SYLLABUS"])
        root = candidate.parent.resolve(strict=True)
        path = candidate.resolve(strict=True)
        if path.parent != root or path.stat().st_size > 32 * 1024 * 1024:
            return None
        data = path.read_bytes()
    except OSError:
        return None
    return (
        data
        if data.startswith(b"%PDF-") and hashlib.sha256(data).hexdigest() == entry["sha256"]
        else None
    )
