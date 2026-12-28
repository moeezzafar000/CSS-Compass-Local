"""The paired export file: one row per (answer, concept), both methods side by side.

The first 14 columns are the D21 kit's `export_template.csv`, in its order, so the kit's own
`score.py` can read a file that meets its stricter rules. The extra columns carry what the
application needs to reproduce its statuses exactly (see `metrics.py`) and the evidence
offsets for audit. The file holds no answer text and no names: coded IDs only.
"""

import csv
from collections import Counter, defaultdict
from pathlib import Path

from scripts.m05_compare.metrics import METHODS, Answer, ConceptRow

TEMPLATE = [
    "response_id",
    "author_code",
    "prompt_key",
    "family_id",
    "split",
    "subject",
    "concept_id",
    "weight",
    "gold",
    "tfidf",
    "minilm",
    "tfidf_caution",
    "minilm_caution",
    "supported",
]
EXTRA = [
    "tfidf_negation",
    "minilm_negation",
    "input_note",
    "tfidf_start",
    "tfidf_end",
    "minilm_start",
    "minilm_end",
]
COLUMNS = TEMPLATE + EXTRA
SPLITS = ("DEV", "TEST")
SUBJECTS = ("PA", "CA")
FLAGS = ("0", "1")
ANSWER_FIELDS = (
    "author_code",
    "prompt_key",
    "family_id",
    "split",
    "subject",
    "supported",
    "input_note",
)


class DatasetError(ValueError):
    """The file breaks a rule. Nothing is scored."""


def require(ok: bool, message: str) -> None:
    if not ok:
        raise DatasetError(message)


def read_rows(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        require(not missing, f"{path.name}: missing columns {missing}")
        return [{k: (v or "").strip() for k, v in row.items()} for row in reader]


def write_rows(path: Path, rows: list[dict[str, object]]) -> None:
    """Refuses to overwrite an existing file."""
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=COLUMNS, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _score(value: str, where: str) -> float:
    try:
        number = float(value)
    except ValueError:
        raise DatasetError(f"{where}: score {value!r} is not a number") from None
    require(-1.0 <= number <= 1.0, f"{where}: score {number} is outside the cosine range")
    return number


def load(path: Path, split: str, *, need_gold: bool = True) -> list[Answer]:
    """Validate and group the rows of one split. Raises `DatasetError` on any problem:
    a missing or invalid score blocks the run (the kit's rule)."""
    require(split in SPLITS, f"unknown split {split}")
    rows = read_rows(path)
    require(bool(rows), f"{path.name}: no rows")
    grouped: dict[str, list[dict[str, str]]] = defaultdict(list)
    prompts: dict[str, tuple[str, str]] = {}
    for n, row in enumerate(rows, start=2):
        where = f"{path.name} line {n}"
        for key in ("response_id", "author_code", "prompt_key", "family_id", "concept_id"):
            require(bool(row[key]), f"{where}: {key} is empty")
        require(row["split"] == split, f"{where}: split {row['split']!r}, expected {split}")
        require(row["subject"] in SUBJECTS, f"{where}: subject must be PA or CA")
        place = (row["subject"], row["family_id"])
        require(
            prompts.setdefault(row["prompt_key"], place) == place,
            f"{where}: prompt family or subject changes",
        )
        for key in (
            "tfidf_caution",
            "minilm_caution",
            "supported",
            "tfidf_negation",
            "minilm_negation",
            "input_note",
        ):
            require(row[key] in FLAGS, f"{where}: {key} must be 0 or 1")
        if need_gold:
            require(row["gold"] in ("0", "1", "2"), f"{where}: gold label must be 0, 1 or 2")
        try:
            weight = float(row["weight"])
        except ValueError:
            raise DatasetError(f"{where}: weight is not a number") from None
        require(weight > 0, f"{where}: weight must be positive")
        if row["supported"] == "1":
            for method in METHODS:
                require(row[method] != "", f"{where}: {method} score is missing")
                _score(row[method], where)
        else:
            for method in METHODS:
                require(row[method] == "", f"{where}: an unsupported answer has no {method} score")
        grouped[row["response_id"]].append(row)

    answers = []
    for response_id, group in grouped.items():
        ids = [r["concept_id"] for r in group]
        require(len(set(ids)) == len(ids), f"{response_id}: a concept appears twice")
        first = group[0]
        require(
            all(all(r[k] == first[k] for k in ANSWER_FIELDS) for r in group),
            f"{response_id}: answer-level columns differ between its rows",
        )
        concepts = {
            method: tuple(
                ConceptRow(
                    concept_id=r["concept_id"],
                    weight=float(r["weight"]),
                    gold=int(r["gold"]) if r["gold"] else -1,
                    score=float(r[method]) if r[method] else None,
                    caution=r[f"{method}_caution"] == "1",
                    negation=r[f"{method}_negation"] == "1",
                )
                for r in group
            )
            for method in METHODS
        }
        answers.append(
            Answer(
                response_id=response_id,
                author_code=first["author_code"],
                prompt_key=first["prompt_key"],
                family_id=first["family_id"],
                subject=first["subject"],
                supported=first["supported"] == "1",
                input_note=first["input_note"] == "1",
                concepts=concepts,
            )
        )
    _same_concepts_per_prompt(answers)
    return answers


def _same_concepts_per_prompt(answers: list[Answer]) -> None:
    seen: dict[str, tuple] = {}
    for a in answers:
        shape = tuple((r.concept_id, r.weight) for r in a.concepts["tfidf"])
        require(
            seen.setdefault(a.prompt_key, shape) == shape,
            f"{a.prompt_key}: answers disagree on concepts or weights",
        )


def ids(answers: list[Answer]) -> dict[str, list[str]]:
    """The IDs that must never cross the development/test split."""
    return {
        "responses": sorted({a.response_id for a in answers}),
        "authors": sorted({a.author_code for a in answers}),
        "prompts": sorted({a.prompt_key for a in answers}),
        "families": sorted({a.family_id for a in answers}),
    }


def protocol_checks(answers: list[Answer], split: str) -> dict[str, bool]:
    """The D24.1 study design: 18 DEV / 12 TEST prompts, half per subject, six distinct
    authors per prompt, four concepts per answer. Reported always; enforced with --protocol."""
    expected = 18 if split == "DEV" else 12
    prompts: dict[str, set[str]] = defaultdict(set)
    answers_per_prompt: Counter = Counter()
    subjects: dict[str, str] = {}
    for a in answers:
        prompts[a.prompt_key].add(a.author_code)
        answers_per_prompt[a.prompt_key] += 1
        subjects[a.prompt_key] = a.subject
    per_subject = Counter(subjects.values())
    return {
        "prompt_count": len(prompts) == expected,
        "subject_balance": per_subject == Counter({"PA": expected // 2, "CA": expected // 2}),
        "six_distinct_authors_per_prompt": all(
            len(authors) == 6 and answers_per_prompt[p] == 6 for p, authors in prompts.items()
        ),
        "four_concepts_per_answer": all(len(a.concepts["tfidf"]) == 4 for a in answers),
    }
