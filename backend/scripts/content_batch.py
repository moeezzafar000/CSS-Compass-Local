"""Read content batch folders for the demo (scripts.load_content). No database access here.

A batch is one folder holding sources.csv, approval.json (optional) and any of the content files
of data/fixtures, in the same shapes, each marked {"_meta": {"set": "real"}}. Subjects and topics
come from data/fixtures/subjects.json. Every check of the ordinary import applies
(scripts.seed_build); a file with an unexpected name is refused, so a typo cannot hide content.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

from app.schemas.resources import SourceKind
from scripts import seed_checks
from scripts.seed_build import REPO_ROOT, Builder, stable_id
from scripts.seed_checks import FixtureError

CONTENT_FILES = (
    "resources.json",
    "lectures.json",
    "rubrics.json",
    "questions_mcq.json",
    "questions_descriptive.json",
    "past_paper_questions.json",
    "questions_mock_paper.json",
)
APPROVAL_FIELDS = {"approved_by", "approved_on", "statement"}
# In the title of a paper entry that has no FPSC original behind it.
THIRD_PARTY_LABEL = "third-party copy, not confirmed by FPSC"
_EMPTY = {"_meta": {"set": "real"}, "resources": [], "lectures": [], "rubrics": [], "questions": []}


@dataclass
class Batch:
    name: str
    documents: dict[str, list[dict[str, Any]]]
    approval: str | None  # the review reason to publish with; None leaves the batch as drafts


class _BatchBuilder(Builder):
    """The ordinary builder, except that missing files are empty, subjects already exist, and a
    paper that says it rests on a third-party copy may be listed under the team's own source."""

    _third_party = False

    def _resource(self, item: dict[str, Any], where: str, seed_set: str) -> dict[str, Any] | None:
        self._third_party = THIRD_PARTY_LABEL in str(item.get("title", ""))
        try:
            return super()._resource(item, where, seed_set)
        finally:
            self._third_party = False

    def _check_source_kind(self, where: str, source_key: str, is_paper: bool, what: str) -> None:
        own = self.source_kinds.get(source_key) == SourceKind.TEAM_AUTHORED.value
        if not (self._third_party and is_paper and own):
            super()._check_source_kind(where, source_key, is_paper, what)

    def _load(self, name: str) -> dict[str, Any]:
        if not (self.fixtures / name).exists():
            return _EMPTY
        return super()._load(name)

    def _users(self) -> None:
        pass  # a batch never adds accounts

    def _subjects(self) -> None:
        body = seed_checks.read_json(REPO_ROOT / "data" / "fixtures" / "subjects.json")
        for subject in body["subjects"]:
            self.subjects[subject["code"]] = stable_id("subject", subject["code"])
            for topic in subject["topics"]:
                self.topics[topic["code"]] = stable_id("topic", topic["code"])
                self.topic_subject[topic["code"]] = subject["code"]


def _approval(folder: Path) -> str | None:
    path = folder / "approval.json"
    if not path.exists():
        return None
    body = seed_checks.read_json(path)
    if set(body) != APPROVAL_FIELDS or not all(
        isinstance(v, str) and v.strip() for v in body.values()
    ):
        raise FixtureError(
            f"{folder.name}/approval.json: needs exactly {', '.join(sorted(APPROVAL_FIELDS))}"
        )
    try:
        date.fromisoformat(body["approved_on"])
    except ValueError as exc:
        raise FixtureError(f"{folder.name}/approval.json: approved_on must be a date") from exc
    reason = f"Approved by {body['approved_by']} on {body['approved_on']}: {body['statement']}"
    if len(reason) > 500:
        raise FixtureError(f"{folder.name}/approval.json: the statement is too long")
    return reason


def _read(folder: Path) -> Batch:
    known = {*CONTENT_FILES, "sources.csv", "approval.json"}
    unknown = sorted(
        p.name
        for p in folder.iterdir()
        if p.name not in known and p.suffix != ".md" and not p.name.startswith(".")
    )
    if unknown:
        raise FixtureError(f"{folder.name}: unknown file(s) {', '.join(unknown)}")
    try:
        data = _BatchBuilder(folder, folder / "sources.csv").build()
    except FixtureError as exc:
        raise FixtureError(f"{folder.name}: {exc}", exc.problems) from exc
    if data.sets != {"real"}:
        raise FixtureError(f"{folder.name}: every file in a batch must say _meta.set 'real'")
    return Batch(folder.name, data.documents, _approval(folder))


def read_batches(root: Path) -> list[Batch]:
    """Every batch under `root`, oldest name first. A key may appear in one batch only; batches
    may repeat a source row if it is the same row."""
    if not root.is_dir():
        return []
    batches = [_read(folder) for folder in sorted(root.iterdir()) if folder.is_dir()]
    seen: dict[tuple[str, Any], tuple[str, dict[str, Any]]] = {}
    problems: list[str] = []
    for batch in batches:
        for collection, documents in batch.documents.items():
            fresh = []
            for document in documents:
                first = seen.get((collection, document["_id"]))
                if first is None:
                    seen[(collection, document["_id"])] = (batch.name, document)
                    fresh.append(document)
                elif collection != "sources" or first[1] != document:
                    name = document.get("title") or document.get("prompt") or document["_id"]
                    problems.append(
                        f"{batch.name}: {collection} '{str(name)[:60]}' repeats a key from "
                        f"{first[0]}"
                    )
            batch.documents[collection] = fresh
    if problems:
        raise FixtureError(f"{len(problems)} key(s) repeat across batches", problems)
    return batches
