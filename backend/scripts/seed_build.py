"""Turn the fixture files in data/ into database documents. No database access here.

Every document gets a stable `_id` made from its fixture key, so the import can be run again
(and other fixtures can refer to a subject, topic or source by its readable key). Content is
checked with the same Pydantic models and type rules the API uses, so a fixture the API would
refuse fails here, with the file and key named. Mistakes the API cannot see are checked too:
repeated keys, a topic from another subject, an unknown source kind, a lecture that is not a
YouTube link, a past-paper question without an official paper source, unknown fields.

Imported content is a DRAFT unless `publish` is set (the caller decides whether that is
allowed). Nothing here marks content reviewed or approved by anyone unless it is published.
"""

import hashlib
from dataclasses import dataclass, field
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from bson import ObjectId
from pydantic import TypeAdapter, ValidationError

from app.schemas.questions import PracticeQuestion, QuestionCreate
from app.schemas.resources import MaterialCreate, SourceKind
from app.schemas.rubrics import SEMANTIC_SUBJECT_CODES, SEMANTIC_TYPES, RubricCreate
from app.services.resource_admin_service import type_issues
from app.services.rubric_admin_service import new_document as rubric_document
from app.services.writing_rules import assessment_mode_for
from scripts import seed_checks
from scripts.seed_checks import FixtureError

__all__ = ["FixtureError", "SeedData", "build", "stable_id"]

SEED_TIME = datetime(2026, 12, 6, 9, 0, tzinfo=UTC)
REPO_ROOT = Path(__file__).resolve().parents[2]
_QUESTION = TypeAdapter(QuestionCreate)
_RUBRIC = TypeAdapter(RubricCreate)
_RESOURCE = TypeAdapter(MaterialCreate)
_OBJECTIVE = {"MCQ", "SHORT"}
_OFFICIAL = SourceKind.OFFICIAL_PAPER.value


def stable_id(kind: str, key: str) -> ObjectId:
    digest = hashlib.sha1(f"css-compass-seed:{kind}:{key}".encode()).digest()
    return ObjectId(digest[:12])


def concept_resource_ids(concept: Any) -> Any:
    """A fixture concept with its `resources` (resource keys) given as `resource_ids`, the
    shape of a rubric version (D40). Anything else is returned unchanged. For tools and tests
    that read data/fixtures/rubrics.json without the seed."""
    if not isinstance(concept, dict) or "resources" not in concept:
        return concept
    fields = {k: v for k, v in concept.items() if k != "resources"}
    return {**fields, "resource_ids": [str(stable_id("resource", k)) for k in concept["resources"]]}


@dataclass
class SeedData:
    """Documents by collection, ready to write. `sets` lists the content sets found.

    `warnings` are worth knowing but do not stop the import. `published` says whether the
    content and its reviewer fields were built as PUBLISHED (placeholder demo content only).
    """

    documents: dict[str, list[dict[str, Any]]] = field(default_factory=dict)
    sets: set[str] = field(default_factory=set)
    warnings: list[str] = field(default_factory=list)
    published: bool = False

    def add(self, collection: str, document: dict[str, Any]) -> None:
        self.documents.setdefault(collection, []).append(document)


class Builder:
    def __init__(self, fixtures: Path, manifest: Path, publish: bool = False) -> None:
        self.fixtures = fixtures
        self.manifest = manifest
        self.publish = publish
        self.data = SeedData(published=publish)
        self.subjects: dict[str, ObjectId] = {}
        self.topics: dict[str, ObjectId] = {}
        self.topic_subject: dict[str, str] = {}
        self.sources: dict[str, ObjectId] = {}
        self.source_kinds: dict[str, str] = {}
        self.rubrics: dict[str, ObjectId] = {}
        self.model_answers: dict[str, str | None] = {}
        self.rubric_types: dict[str, str] = {}
        self.rubric_subjects: dict[str, str] = {}
        self.resource_keys: set[str] = set()
        self.reviewer_id: ObjectId | None = None
        self.syllabus_version = ""
        self.problems: list[str] = []
        self._claimed: dict[str, dict[str, str]] = {}
        self._sets: dict[str, str] = {}  # content set -> first file that named it

    # ---- helpers -----------------------------------------------------------

    def _problem(self, where: str, message: str) -> None:
        self.problems.append(f"{where}: {message}")

    def _claim(self, kind: str, key: object, where: str) -> bool:
        """Each key may be used once per kind. Case differences do not make a new key."""
        if not isinstance(key, str) or not key.strip():
            self._problem(where, f"the {kind} key must be text that is not empty")
            return False
        seen = self._claimed.setdefault(kind, {})
        folded = key.strip().casefold()
        if folded in seen:
            first = seen[folded]
            twice = "listed twice in this file" if first == where else f"first used in {first}"
            self._problem(where, f"repeats the {kind} key '{key}' ({twice})")
            return False
        seen[folded] = where
        return True

    def _load(self, name: str) -> dict[str, Any]:
        body = seed_checks.read_json(self.fixtures / name)
        self._note_set(seed_checks.set_name(body, name), name)
        return body

    def _note_set(self, value: str, name: str) -> None:
        self.data.sets.add(value)
        self._sets.setdefault(value, name)

    def _tag(self, document: dict[str, Any], seed_set: str) -> dict[str, Any]:
        return {**document, "seed_set": seed_set}

    def _lookup(self, table: dict[str, ObjectId], key: str, what: str, where: str) -> ObjectId:
        if key not in table:
            raise FixtureError(f"{where}: unknown {what} '{key}'")
        return table[key]

    def _fields(self, item: dict[str, Any], allowed: set[str], where: str) -> None:
        """Refuse fields nobody reads: they would be dropped without a word."""
        unknown = sorted(set(item) - allowed)
        if unknown:
            raise FixtureError(f"{where}: unknown field(s) {', '.join(unknown)} would be ignored")

    def _need(self, item: dict[str, Any], names: tuple[str, ...], where: str) -> None:
        missing = [n for n in names if n not in item]
        if missing:
            raise FixtureError(f"{where}: missing field(s) {', '.join(missing)}")

    def _refs(self, item: dict[str, Any], where: str) -> dict[str, Any]:
        self._need(item, ("subject", "topics", "source"), where)
        subject = self._lookup(self.subjects, item["subject"], "subject", where)
        codes = item["topics"]
        if not isinstance(codes, list) or not codes:
            raise FixtureError(f"{where}: topics must be a list with at least one topic")
        if len(set(codes)) != len(codes):
            self._problem(where, "lists the same topic twice")
        topics = []
        for code in codes:
            topics.append(self._lookup(self.topics, code, "topic", where))
            owner = self.topic_subject[code]
            if owner != item["subject"]:
                self._problem(
                    where, f"topic '{code}' belongs to subject '{owner}', not '{item['subject']}'"
                )
        source = self._lookup(self.sources, item["source"], "source", where)
        return {
            "subject_id": str(subject),
            "topic_ids": [str(t) for t in topics],
            "source_id": str(source),
        }

    def _check_source_kind(self, where: str, source_key: str, is_paper: bool, what: str) -> None:
        """BR-01: official status belongs only to the real official source, and papers need it."""
        kind = self.source_kinds.get(source_key)
        if is_paper and kind != _OFFICIAL:
            self._problem(
                where, f"{what} needs an {_OFFICIAL} source, but '{source_key}' is {kind}"
            )
        if not is_paper and kind == _OFFICIAL:
            self._problem(
                where,
                f"source '{source_key}' is {_OFFICIAL}, which only papers and "
                f"past-paper questions may use, not {what}",
            )

    def _validated(self, adapter: Any, payload: dict[str, Any], where: str) -> Any:
        try:
            return adapter.validate_python(payload)
        except ValidationError as exc:
            problems = "; ".join(
                f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors()
            )
            raise FixtureError(f"{where}: {problems}") from exc

    # ---- fixture files -----------------------------------------------------

    def build(self) -> SeedData:
        try:
            self._users()
            self._subjects()
            self._sources()
            self._resources()
            self._lectures()
            self._rubrics_and_questions()
        except FixtureError as exc:
            raise FixtureError(str(exc), [*self.problems, *exc.problems]) from exc
        if len(self.data.sets) > 1:
            named = ", ".join(f"{name} says {value}" for value, name in sorted(self._sets.items()))
            self._problem("content sets", f"the files mix placeholder and real content ({named})")
        if self.problems:
            raise FixtureError(
                f"{len(self.problems)} problem(s) in the import files", self.problems
            )
        return self.data

    def _users(self) -> None:
        body = self._load("users.json")
        for index, item in enumerate(seed_checks.items(body, "users.json", "users"), start=1):
            where = f"users.json user {index}"
            self._need(item, ("email", "name", "role"), where)
            self._fields(item, seed_checks.USER_FIELDS, where)
            email = str(item["email"]).strip().lower()
            if not email.endswith("@example.test"):
                raise FixtureError(f"users.json: '{email}' must end in @example.test")
            if not self._claim("user", email, f"users.json {email}"):
                continue
            user_id = stable_id("user", email)
            if item["role"] == "ADMIN" and item.get("reviewer_capability"):
                self.reviewer_id = user_id
            self.data.add(
                "users",
                {
                    "_id": user_id,
                    "email_normalized": email,
                    "name": item["name"],
                    "role": item["role"],
                    "reviewer_capability": bool(item.get("reviewer_capability")),
                    "status": "ACTIVE",
                    "preferences": None,
                    "seed_set": body["_meta"]["set"],
                    "created_at": SEED_TIME,
                    "updated_at": SEED_TIME,
                },
            )
        if self.reviewer_id is None:
            raise FixtureError("users.json: needs one admin with reviewer_capability true")

    def _subjects(self) -> None:
        body = self._load("subjects.json")
        seed_set = body["_meta"]["set"]
        version = body.get("syllabus_version")
        if not isinstance(version, str) or not version.strip():
            raise FixtureError("subjects.json: syllabus_version must be text that is not empty")
        self.syllabus_version = version
        for subject in seed_checks.items(body, "subjects.json", "subjects"):
            where = f"subjects.json {subject.get('code')}"
            self._need(subject, ("code", "name", "group", "display_order", "topics"), where)
            self._fields(subject, seed_checks.SUBJECT_FIELDS, where)
            if not self._claim("subject", subject["code"], where):
                continue
            subject_id = stable_id("subject", subject["code"])
            self.subjects[subject["code"]] = subject_id
            self.data.add(
                "subjects",
                self._tag(
                    {
                        "_id": subject_id,
                        "code": subject["code"],
                        "name": subject["name"],
                        "group": subject["group"],
                        "syllabus_version": self.syllabus_version,
                        "display_order": subject["display_order"],
                        "available_content_count": 0,
                    },
                    seed_set,
                ),
            )
            for topic in seed_checks.items(subject, where, "topics"):
                topic_where = f"subjects.json topic {topic.get('code')}"
                self._need(topic, ("code", "name", "display_order"), topic_where)
                self._fields(topic, seed_checks.TOPIC_FIELDS, topic_where)
                if not self._claim("topic", topic["code"], topic_where):
                    continue
                topic_id = stable_id("topic", topic["code"])
                self.topics[topic["code"]] = topic_id
                self.topic_subject[topic["code"]] = subject["code"]
                self.data.add(
                    "topics",
                    self._tag(
                        {
                            "_id": topic_id,
                            "subject_id": subject_id,
                            "parent_id": None,
                            "code": topic["code"],
                            "name": topic["name"],
                            "syllabus_version": self.syllabus_version,
                            "display_order": topic["display_order"],
                            "available_content_count": 0,
                        },
                        seed_set,
                    ),
                )

    def _sources(self) -> None:
        rows = seed_checks.read_sources(self.manifest)
        marked = [row for row in rows if "[Placeholder]" in row["title"]]
        if marked and len(marked) != len(rows):
            name = self.manifest.name
            self._problem(name, "some sources are marked [Placeholder] and some are not")
        self._note_set("placeholder" if marked else "real", self.manifest.name)
        kinds = sorted(kind.value for kind in SourceKind)
        for row in rows:
            where = f"{self.manifest.name} row {row['_row']} ({row['key'] or 'no key'})"
            for column in ("key", "publisher", "title", "access_date", "permission_basis"):
                if not row[column]:
                    self._problem(where, f"'{column}' is empty")  # BR-01: provenance is required
            if row["source_kind"] not in kinds:
                self._problem(
                    where, f"source_kind '{row['source_kind']}' must be one of {', '.join(kinds)}"
                )
            if row["url"] and not row["url"].startswith(("https://", "http://")):
                self._problem(where, f"url '{row['url']}' must start with https:// or http://")
            try:
                accessed = date.fromisoformat(row["access_date"])
            except ValueError:
                self._problem(
                    where, f"access_date '{row['access_date']}' must look like 2026-12-06"
                )
                continue
            if accessed > datetime.now(UTC).date():
                self._problem(where, f"access_date '{row['access_date']}' is in the future")
            if not row["key"] or not self._claim("source", row["key"], where):
                continue
            source_id = stable_id("source", row["key"])
            self.sources[row["key"]] = source_id
            self.source_kinds[row["key"]] = row["source_kind"]
            self.data.add(
                "sources",
                {
                    "_id": source_id,
                    "publisher": row["publisher"],
                    "title": row["title"],
                    "url": row["url"] or None,
                    "file_hash": None,
                    "access_date": datetime(
                        accessed.year, accessed.month, accessed.day, tzinfo=UTC
                    ),
                    "permission_basis": row["permission_basis"],
                    "source_kind": row["source_kind"],
                    # Naming a reviewer says someone checked the source: only the published
                    # placeholder demo does that. A draft import leaves it empty.
                    "reviewer_id": self.reviewer_id if self.publish else None,
                },
            )

    def _resource(self, item: dict[str, Any], where: str, seed_set: str) -> dict[str, Any] | None:
        self._need(item, ("key", "title", "source"), where)
        keys = (
            "type",
            "title",
            "year",
            "body_markdown",
            "video_url",
            "canonical_url",
            "author",
            "chapters",
        )
        payload = {**self._refs(item, where), **{k: item[k] for k in keys if k in item}}
        valid = self._validated(_RESOURCE, payload, where)
        fields = valid.model_dump(mode="json")
        # The same content rules the admin form applies (notes need text, papers a year,
        # lectures a YouTube link). A link that is not YouTube only warns in placeholder data.
        for issue in type_issues(fields):
            message = f"{issue.path}: {issue.issue}"
            if issue.issue == "not_a_youtube_link" and seed_set == "placeholder":
                self.data.warnings.append(f"{where}: {message} (allowed in placeholder content)")
            else:
                self._problem(where, message)
        self._check_source_kind(
            where, item["source"], fields["type"] == "PAPER", f"a {fields['type']} resource"
        )
        for name in ("author", "chapters"):
            if fields.get(name) is None:
                fields.pop(name, None)  # absent stays absent: nothing is made up for a book
        if fields["type"] == "BOOK":
            missing = [n for n in ("author", "chapters") if n not in fields]
            if missing:
                self.data.warnings.append(
                    f"{where}: no {' or '.join(missing)} recorded (the book page says so)"
                )
        if not self._claim("resource", item["key"], where):
            return None
        self.resource_keys.add(item["key"])
        status = "PUBLISHED" if self.publish else "DRAFT"
        return self._tag(
            {
                **fields,
                "_id": stable_id("resource", item["key"]),
                "subject_id": self.subjects[item["subject"]],
                "topic_ids": [self.topics[t] for t in item["topics"]],
                "source_id": self.sources[item["source"]],
                "file_key": None,
                "status": status,
                "revision": 1,
                "reviewer_id": self.reviewer_id if self.publish else None,
                "published_at": SEED_TIME if self.publish else None,
                "updated_at": SEED_TIME,
            },
            seed_set,
        )

    def _resources(self) -> None:
        body = self._load("resources.json")
        for item in seed_checks.items(body, "resources.json", "resources"):
            where = f"resources.json {item.get('key')}"
            self._need(item, ("type",), where)
            self._fields(item, seed_checks.RESOURCE_FIELDS, where)
            document = self._resource(item, where, body["_meta"]["set"])
            if document is not None:
                self.data.add("resources", document)

    def _lectures(self) -> None:
        body = self._load("lectures.json")
        for item in seed_checks.items(body, "lectures.json", "lectures"):
            where = f"lectures.json {item.get('key')}"
            self._need(item, ("video_url", "channel", "duration_min"), where)
            self._fields(item, seed_checks.LECTURE_FIELDS, where)
            if not isinstance(item["channel"], str) or not item["channel"].strip():
                self._problem(where, "channel must be text that is not empty")
            minutes = item["duration_min"]
            if isinstance(minutes, bool) or not isinstance(minutes, int) or minutes <= 0:
                self._problem(where, "duration_min must be a whole number of minutes above 0")
            document = self._resource({**item, "type": "VIDEO"}, where, body["_meta"]["set"])
            if document is not None:
                document["channel"] = item["channel"]
                document["duration_min"] = item["duration_min"]
                self.data.add("resources", document)

    def _question(self, item: dict[str, Any], where: str, seed_set: str) -> dict[str, Any] | None:
        self._need(item, ("key", "prompt", "max_mark"), where)
        if item.get("practice_only") is not None:
            return self._practice_question(item, where, seed_set)
        kind = item.get("type", "MCQ" if "options" in item else "DESCRIPTIVE")
        shape = kind if kind in _OBJECTIVE else "WRITTEN"
        self._fields(item, seed_checks.QUESTION_FIELDS[shape], where)
        payload: dict[str, Any] = {
            **self._refs(item, where),
            "type": kind,
            "prompt": item["prompt"],
            "max_mark": item["max_mark"],
        }
        if item.get("past_paper") is not None:
            payload["past_paper"] = item["past_paper"]  # checked by the same schema as API-29
        if kind == "MCQ":
            self._need(item, ("options", "correct"), where)
            payload.update(options=item["options"], key={"option_id": item["correct"]})
            if item.get("explanation") is not None:  # checked by the same schema as API-29
                payload["key"]["explanation"] = item["explanation"]
        elif kind == "SHORT":
            self._need(item, ("accepted_answers",), where)
            payload["key"] = {"accepted_answers": item["accepted_answers"]}
            if item.get("tolerance") is not None:  # checked by the same schema as API-29
                payload["key"]["tolerance"] = item["tolerance"]
        else:
            self._need(item, ("rubric",), where)
            rubric_key = item["rubric"]
            rubric_id = self._lookup(self.rubrics, rubric_key, "rubric", where)
            if self.rubric_types[rubric_key] != kind:
                raise FixtureError(f"{where}: rubric '{rubric_key}' is not for {kind} questions")
            if self.rubric_subjects[rubric_key] != item["subject"]:
                self._problem(
                    where,
                    f"rubric '{rubric_key}' is for subject '{self.rubric_subjects[rubric_key]}', "
                    f"not '{item['subject']}'",
                )
            payload.update(
                key={"model_answer": self.model_answers[rubric_key]},
                rubric_version_id=str(rubric_id),
                word_limit=item.get("word_limit"),
            )
        valid = self._validated(_QUESTION, payload, where).model_dump(mode="json")
        paper = valid.get("past_paper")
        self._check_source_kind(
            where,
            item["source"],
            paper is not None,
            "a past-paper question" if paper else "questions",
        )
        if paper is not None:
            number = f"{item['subject']} {paper['year']} question {paper['question_no']}"
            self._claim("past-paper question", number, where)
        if not self._claim("question", item["key"], where):
            return None
        document = {
            **valid,
            "_id": stable_id("question_version", item["key"]),
            "question_id": stable_id("question", item["key"]),
            "version": 1,
            "subject_id": self.subjects[item["subject"]],
            "topic_ids": [self.topics[t] for t in item["topics"]],
            "source_id": self.sources[item["source"]],
            "options": valid.get("options"),
            "rubric_version_id": (
                ObjectId(valid["rubric_version_id"]) if valid.get("rubric_version_id") else None
            ),
            "word_limit": valid.get("word_limit"),
            "assessment_mode": assessment_mode_for(kind),
            "generated": False,
            "status": "PUBLISHED" if self.publish else "DRAFT",
            "revision": 1,
            "created_at": SEED_TIME,
            "updated_at": SEED_TIME,
        }
        if document.get("past_paper") is None:
            document.pop("past_paper", None)  # an ordinary question carries no empty block
        return self._tag(document, seed_set)

    def _practice_question(
        self, item: dict[str, Any], where: str, seed_set: str
    ) -> dict[str, Any] | None:
        """M03 unmarked writing practice (D60): no rubric, no key, nothing can mark it."""
        self._need(item, ("based_on",), where)
        self._fields(item, seed_checks.QUESTION_FIELDS["PRACTICE"], where)
        payload: dict[str, Any] = {
            **self._refs(item, where),
            "type": item.get("type", "DESCRIPTIVE"),
            "prompt": item["prompt"],
            "max_mark": item["max_mark"],
            "practice_only": item["practice_only"],
            "based_on": item["based_on"],
            "word_limit": item.get("word_limit"),
        }
        valid = self._validated(TypeAdapter(PracticeQuestion), payload, where).model_dump(
            mode="json"
        )
        self._check_source_kind(where, item["source"], False, "a writing-practice question")
        if not self._claim("question", item["key"], where):
            return None
        document = {
            **valid,
            "_id": stable_id("question_version", item["key"]),
            "question_id": stable_id("question", item["key"]),
            "version": 1,
            "subject_id": self.subjects[item["subject"]],
            "topic_ids": [self.topics[t] for t in item["topics"]],
            "source_id": self.sources[item["source"]],
            "options": None,
            "rubric_version_id": None,
            "assessment_mode": "UNMARKED",
            "generated": False,
            "status": "PUBLISHED" if self.publish else "DRAFT",
            "revision": 1,
            "created_at": SEED_TIME,
            "updated_at": SEED_TIME,
        }
        document.pop("past_paper", None)
        return self._tag(document, seed_set)

    def _concept_links(self, concepts: Any, where: str) -> Any:
        """A concept names its study notes by resource key (`resources`); the rubric stores ids.

        A key from these files must exist here. A key that is not here is a note from an
        approved content batch (loaded later, same stable id): it is kept with a warning, and
        the link shows only once that note is PUBLISHED (FR-030). `scripts.load_content` reports
        every link that still points at nothing published."""
        if not isinstance(concepts, list):
            return concepts
        linked = []
        for concept in concepts:
            if not isinstance(concept, dict) or "resources" not in concept:
                linked.append(concept)
                continue
            keys = concept["resources"]
            if "resource_ids" in concept:
                raise FixtureError(
                    f"{where}: give a concept 'resources' or 'resource_ids', not both"
                )
            if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
                raise FixtureError(
                    f"{where}: a concept's resources must be a list of resource keys"
                )
            for key in keys:
                if key not in self.resource_keys:
                    self.data.warnings.append(
                        f"{where}: concept '{concept.get('id')}' links to '{key}', which is not in "
                        "these files; it shows once a content batch publishes it"
                    )
            linked.append(concept_resource_ids(concept))
        return linked

    def _rubric(self, item: dict[str, Any], where: str, seed_set: str) -> dict[str, Any] | None:
        self._need(item, ("key", "subject", "sources"), where)
        sources = [self._lookup(self.sources, key, "source", where) for key in item["sources"]]
        subject = self._lookup(self.subjects, item["subject"], "subject", where)
        payload = {
            **{k: v for k, v in item.items() if k not in ("key", "subject", "sources")},
            "subject_id": str(subject),
            "source_refs": [str(source) for source in sources],
        }
        if "concepts" in payload:
            payload["concepts"] = self._concept_links(payload["concepts"], where)
        valid = self._validated(_RUBRIC, payload, where)
        if valid.question_type in SEMANTIC_TYPES and item["subject"] not in SEMANTIC_SUBJECT_CODES:
            raise FixtureError(f"{where}: concept rubrics are only for PA and CA")
        for source_key in item["sources"]:
            self._check_source_kind(where, source_key, False, "rubrics")
        if not self._claim("rubric", item["key"], where):
            return None
        document = rubric_document(valid, stable_id("rubric", item["key"]), 1, SEED_TIME)
        document["_id"] = stable_id("rubric_version", item["key"])
        if self.publish:
            document.update(status="PUBLISHED", approved_by=self.reviewer_id, approved_at=SEED_TIME)
        return self._tag(document, seed_set)

    def _rubrics_and_questions(self) -> None:
        body = self._load("rubrics.json")
        for item in seed_checks.items(body, "rubrics.json", "rubrics"):
            where = f"rubrics.json {item.get('key')}"
            document = self._rubric(item, where, body["_meta"]["set"])
            if document is None:
                continue
            self.rubrics[item["key"]] = document["_id"]
            self.model_answers[item["key"]] = document["model_answer"]
            self.rubric_types[item["key"]] = document["question_type"]
            self.rubric_subjects[item["key"]] = item["subject"]
            self.data.add("rubric_versions", document)
        for name in (
            "questions_mcq.json",
            "questions_descriptive.json",
            "past_paper_questions.json",
            "questions_mock_paper.json",
        ):
            body = self._load(name)
            for item in seed_checks.items(body, name, "questions"):
                where = f"{name} {item.get('key')}"
                document = self._question(item, where, body["_meta"]["set"])
                if document is not None:
                    self.data.add("question_versions", document)


def build(
    fixtures: Path | None = None, manifest: Path | None = None, publish: bool = False
) -> SeedData:
    data_dir = REPO_ROOT / "data"
    builder = Builder(
        fixtures or data_dir / "fixtures",
        manifest or data_dir / "manifests" / "sources.csv",
        publish=publish,
    )
    return builder.build()
