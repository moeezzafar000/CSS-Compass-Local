"""Load and check the notes and queries for the M08 retrieval comparison (E5, DEV only).

Notes file: JSON `{"resources": [{key, type, title, subject, topics, body_markdown}, ...]}`,
the layout of the D21 kit's `dev/resources.json`. Queries file: CSV with the columns
`query_id, family_id, split, subject, topic, query, relevant_resource_keys, answerable`, the
layout of the kit's `dev/retrieval_queries.csv` (relevant keys separated by `;`).

The comparison (`run.py`) reads the development split only: rows whose split is not DEV are
refused. The one-off held-out check (`heldout.py`) reads TEST rows only. Paths through a
TEST or private folder (the D21 kit's held-out material) are always refused.
"""

import csv
import json
from dataclasses import dataclass
from pathlib import Path

from app.services.retrieval import MAX_QUERY_CHARS

QUERY_COLUMNS = (
    "query_id",
    "family_id",
    "split",
    "subject",
    "topic",
    "query",
    "relevant_resource_keys",
    "answerable",
)
FORBIDDEN_FOLDERS = {"test", "private-do-not-open"}


class DataError(ValueError):
    """The inputs break a rule of the comparison; nothing is scored."""


def require(ok: bool, message: str) -> None:
    if not ok:
        raise DataError(message)


@dataclass(frozen=True)
class Note:
    key: str
    type: str
    title: str
    subject: str
    topics: tuple[str, ...]
    body_markdown: str


@dataclass(frozen=True)
class Query:
    query_id: str
    family_id: str
    subject: str
    topic: str
    text: str
    relevant: tuple[str, ...]  # empty for an unsupported query

    @property
    def answerable(self) -> bool:
        return bool(self.relevant)


def check_path(path: Path) -> None:
    """Refuse any path through a TEST or private folder (held-out material stays closed)."""
    parts = {part.casefold() for part in path.resolve().parts}
    require(not parts & FORBIDDEN_FOLDERS, f"{path}: TEST or private folders are not read")


def load_notes(path: Path) -> list[Note]:
    check_path(path)
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    require(isinstance(data, dict) and isinstance(data.get("resources"), list), "no resources")
    notes = []
    for row in data["resources"]:
        require(isinstance(row, dict), "a resource is not an object")
        key = row.get("key")
        require(isinstance(key, str) and key.strip() != "", "a resource has no key")
        body, topics = row.get("body_markdown"), row.get("topics")
        require(isinstance(body, str) and body.strip() != "", f"{key}: empty body")
        require(
            isinstance(topics, list) and topics and all(isinstance(t, str) for t in topics),
            f"{key}: topics must be a list of codes",
        )
        require(row.get("type") != "VIDEO", f"{key}: VIDEO links have no text to search")
        notes.append(
            Note(
                key=key,
                type=str(row.get("type") or "NOTE"),
                title=str(row.get("title") or key),
                subject=str(row.get("subject") or ""),
                topics=tuple(topics),
                body_markdown=body,
            )
        )
    require(len(notes) > 0, "no resources")
    require(len({n.key for n in notes}) == len(notes), "duplicate resource key")
    return notes


def load_queries(path: Path, notes: list[Note], split: str = "DEV") -> list[Query]:
    check_path(path)
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        require(tuple(reader.fieldnames or ()) == QUERY_COLUMNS, "unexpected query columns")
        rows = list(reader)
    require(len(rows) > 0, "no queries")
    keys = {n.key: n for n in notes}
    queries = []
    for row in rows:
        qid = row["query_id"].strip()
        require(qid != "", "a query has no ID")
        require(row["split"] == split, f"{qid}: only {split} queries are read here")
        text = row["query"]
        require(text.strip() != "", f"{qid}: empty query")
        require(len(text) <= MAX_QUERY_CHARS, f"{qid}: over {MAX_QUERY_CHARS} characters")
        relevant = tuple(k for k in row["relevant_resource_keys"].split(";") if k)
        require(len(relevant) == len(set(relevant)), f"{qid}: duplicate relevant key")
        require(row["answerable"] == str(int(bool(relevant))), f"{qid}: answerable flag")
        pool = {n.key for n in notes if n.subject == row["subject"] and row["topic"] in n.topics}
        require(pool != set(), f"{qid}: no note in its subject and topic")
        require(set(relevant) <= pool, f"{qid}: a relevant key is not in its topic")
        require(all(k in keys for k in relevant), f"{qid}: unknown relevant key")
        queries.append(
            Query(
                query_id=qid,
                family_id=row["family_id"],
                subject=row["subject"],
                topic=row["topic"],
                text=text,
                relevant=relevant,
            )
        )
    require(len({q.query_id for q in queries}) == len(queries), "duplicate query ID")
    return queries
