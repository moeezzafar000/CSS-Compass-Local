"""Can the fact checker catch wrong facts that MiniLM matching shows as "detected"?

    uv run python -m scripts.m05_factcheck.run quick --scientsbank train.parquet --out DIR
    uv run python -m scripts.m05_factcheck.run final --beetle DIR --lock lock.json --out DIR

The plan and the pass rule, written before any score, are in
`docs/experiments/M05-fact-check.md`. `quick` picks the limit on development answers and writes a
lock only when it passes. `final` runs once with the locked limit. Public science answers: nothing
here is CSS accuracy.

Needs `uv sync --group semantic --group experiments` and `--with pyarrow`. Nothing written here
holds answer text.
"""

import argparse
import csv
import hashlib
import json
import sys
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.ai.encoder import SentenceEncoder
from app.services import semantic_evaluation as m05
from scripts.m05_factcheck import checker as fact_checker
from scripts.m05_public import prepare
from scripts.m05_public import run as public

LIMITS = (0.50, 0.60, 0.70, 0.80, 0.90, 0.95, 0.99)
MIN_CAUGHT, QUICK_MAX_ALARMS, FINAL_MAX_ALARMS = 1 / 3, 0.05, 0.10
CORRECT, CONTRADICTORY = 0, 1  # class ids, the same in both datasets
BEETLE_SHA256 = {
    "test-ua-00001": "e07111512fb0e4f71fd5fa28650f779bd500c18f34a58c70984590a2fabdf0ee",
    "test-uq-00001": "183698a376a1760d425c19d136f96ce276b7118097b55fac093975dc86f61702",
}


@dataclass(frozen=True)
class Row:
    id: str
    part: str
    question: str
    label: int
    similarity: float | None
    detected: bool  # shown as "detected" by the app today
    contradicts: float | None = None
    agrees: float | None = None


def items(part: str, rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    """A question is its text plus its reference answer."""
    return [
        {
            "id": r["id"],
            "part": part,
            "question": hashlib.sha256(
                f"{r['question']}\n{r['reference_answer']}".encode()
            ).hexdigest()[:12],
            "reference": r["reference_answer"],
            "answer": r["student_answer"],
            "label": r["label"],
        }
        for r in rows
    ]


def score(
    data: Sequence[dict[str, Any]],
    encoder: SentenceEncoder,
    checker: fact_checker.FactChecker,
) -> list[Row]:
    """The app's own matching, then the checker on the sentence the app would show."""
    found, pairs = [], []
    for item in data:
        rubric = {
            "question_type": "DESCRIPTIVE",
            "concepts": [public._concept(item, [])],
            "concepts_hash": hashlib.sha256(item["reference"].encode()).hexdigest(),
        }
        result = m05.evaluate_answer(
            item["answer"], rubric, "PA", encoder=encoder, config=public.CONFIG
        ).concepts[0]
        found.append(result)
        if result.evidence is not None:
            e = result.evidence
            pairs.append((item["answer"][e.focus_start : e.focus_end], item["reference"]))
    checked = iter(checker.check(pairs))
    rows = []
    for item, result in zip(data, found, strict=True):
        said = next(checked) if result.evidence is not None else None
        rows.append(
            Row(
                item["id"],
                item["part"],
                item["question"],
                item["label"],
                result.similarity,
                shown_today(result.similarity, bool(result.caution_rule_ids)),
                None if said is None else float(said[fact_checker.CONTRADICTS]),
                None if said is None else float(said[fact_checker.AGREES]),
            )
        )
    return rows


def shown_today(similarity: float | None, caution: bool) -> bool:
    if similarity is None:
        return False
    return m05.concept_status(similarity, caution, m05.DEFAULT_CONFIG) is m05.ConceptStatus.DETECTED


def flags(rows: Sequence[Row], limit: float) -> np.ndarray:
    low = m05.DEFAULT_CONFIG.t_low
    return np.array(
        [
            r.contradicts is not None and (r.similarity or 0) >= low and r.contradicts >= limit
            for r in rows
        ]
    )


def measures(rows: Sequence[Row], limit: float, weights: np.ndarray) -> dict[str, float]:
    """Every planned share for one set of answer weights (the bootstrap passes its draws)."""
    label = np.array([r.label for r in rows])
    today = np.array([r.detected for r in rows])
    related = np.array([(r.similarity or 0) >= m05.DEFAULT_CONFIG.t_low for r in rows])
    flag = flags(rows, limit)
    correct, wrong, after = label == CORRECT, label == CONTRADICTORY, today & ~flag

    def share(top: np.ndarray, bottom: np.ndarray) -> float:
        under = weights[bottom].sum()
        return float(weights[top & bottom].sum() / under) if under else float("nan")

    out = {
        "caught": share(flag, today & wrong),
        "false_alarms": share(flag, today & correct),
        "precision_today": share(correct, today),
        "precision_after": share(correct, after),
        "recall_today": share(today, correct),
        "recall_after": share(after, correct),
        "wrong_facts_shown_detected_today": share(today, wrong),
        "wrong_facts_shown_detected_after": share(after, wrong),
        "caught_related": share(flag, related & wrong),
        "false_alarms_related": share(flag, related & correct),
    }
    out["precision_gain"] = out["precision_after"] - out["precision_today"]
    return out


def aucs(rows: Sequence[Row]) -> dict[str, float | None]:
    """Reported only. Contradiction: contradictory against correct answers. Others: correct
    against all the rest."""
    label = np.array([r.label for r in rows])
    ones = np.ones(len(rows))

    def values(name: str) -> np.ndarray:
        return np.array([-1.0 if getattr(r, name) is None else getattr(r, name) for r in rows])

    two = (label == CORRECT) | (label == CONTRADICTORY)
    return {
        "contradiction_score": public._number(
            public.auc(values("contradicts")[two], (label == CONTRADICTORY)[two], ones[two])
        ),
        "agrees_score": public._number(public.auc(values("agrees"), label == CORRECT, ones)),
        "minilm_similarity": public._number(
            public.auc(values("similarity"), label == CORRECT, ones)
        ),
    }


def report(rows: Sequence[Row], limit: float) -> dict[str, Any]:
    value = measures(rows, limit, np.ones(len(rows)))
    samples = [measures(rows, limit, w) for w in public.question_weights(rows)]
    label = np.array([r.label for r in rows])
    today, flag = np.array([r.detected for r in rows]), flags(rows, limit)
    return {
        "answers": len(rows),
        "questions": len({(r.part, r.question) for r in rows}),
        "correct": int((label == CORRECT).sum()),
        "contradictory": int((label == CONTRADICTORY).sum()),
        "detected_today": {
            "correct": int((today & (label == CORRECT)).sum()),
            "contradictory": int((today & (label == CONTRADICTORY)).sum()),
            "correct_flagged": int((today & flag & (label == CORRECT)).sum()),
            "contradictory_flagged": int((today & flag & (label == CONTRADICTORY)).sum()),
        },
        "limit": limit,
        "measures": {
            name: {
                "value": public._number(v),
                **public._interval(np.array([s[name] for s in samples])),
            }
            for name, v in value.items()
        },
        "auc": aucs(rows),
    }


def choose(rows: Sequence[Row]) -> tuple[list[dict[str, Any]], float | None]:
    """The plan's quick-test rule: few enough false alarms, then the most caught."""
    ones = np.ones(len(rows))
    grid = [{"limit": c, **measures(rows, c, ones)} for c in LIMITS]
    allowed = [g for g in grid if g["false_alarms"] <= QUICK_MAX_ALARMS]
    best = max(allowed, key=lambda g: (g["caught"], g["limit"]), default=None)
    passed = best is not None and best["caught"] >= MIN_CAUGHT
    return grid, best["limit"] if best is not None and passed else None


def final_pass(result: dict[str, Any]) -> bool:
    m = result["measures"]
    bounds = m["precision_gain"]["bounds"]
    return bool(
        m["caught"]["value"] >= MIN_CAUGHT
        and m["false_alarms"]["value"] <= FINAL_MAX_ALARMS
        and bounds
        and bounds[0] > 0
    )


def scripts_digest() -> str:
    here = Path(__file__).resolve()
    files = [here, Path(public.__file__), Path(fact_checker.__file__), Path(m05.__file__)]
    return hashlib.sha256("".join(public._digest(f) for f in files).encode()).hexdigest()


def _read(path: Path, digest: str) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    if public._digest(path) != digest:
        raise SystemExit(f"{path} is not the expected copy (SHA-256 differs)")
    return pq.read_table(path).to_pylist()


def _write_scores(path: Path, rows: Sequence[Row]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        names = list(Row.__dataclass_fields__)
        writer.writerow(names)
        writer.writerows([getattr(r, n) for n in names] for r in rows)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("phase", choices=("quick", "final"))
    parser.add_argument("--scientsbank", type=Path, help="train.parquet, for quick")
    parser.add_argument("--beetle", type=Path, help="folder of the Beetle test files, for final")
    parser.add_argument("--lock", type=Path, help="needed for final")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    quick = args.phase == "quick"
    if quick != (args.scientsbank is not None) or quick == (args.beetle is not None):
        parser.error("quick takes --scientsbank, final takes --beetle")
    if quick == (args.lock is not None):
        parser.error("final needs --lock, and quick takes none")
    report_path = args.out / f"{args.phase}.json"
    if report_path.exists():
        raise SystemExit(f"{report_path} exists; the first result is kept")
    if quick:
        data = items("train", _read(args.scientsbank, prepare.SHA256["train"]))
    else:
        lock = json.loads(args.lock.read_text(encoding="utf-8"))
        if lock["scripts_sha256"] != scripts_digest():
            raise SystemExit("the code changed since the lock")
        data = [
            row
            for name, digest in BEETLE_SHA256.items()
            for row in items(name[:7], _read(args.beetle / f"{name}.parquet", digest))
        ]
    from app.ai.encoder import MiniLMEncoder

    rows = score(data, MiniLMEncoder(), fact_checker.NliFactChecker())
    args.out.mkdir(parents=True, exist_ok=True)
    head = {"notice": public.NOTICE, "phase": args.phase, "model": fact_checker.MODEL_ID}
    if quick:
        grid, limit = choose(rows)
        shown = limit if limit is not None else LIMITS[-1]
        result = {**head, "passed": limit is not None, "grid": grid, **report(rows, shown)}
        if limit is not None:
            lock = {
                "limit": limit,
                "model": fact_checker.MODEL_ID,
                "revision": fact_checker.REVISION,
                "scripts_sha256": scripts_digest(),
                "beetle_sha256": BEETLE_SHA256,
            }
            public._write_json(args.out / "lock.json", lock)
    else:
        found = report(rows, lock["limit"])
        parts = {
            p: report([r for r in rows if r.part == p], lock["limit"])
            for p in ("test-ua", "test-uq")
        }
        result = {**head, "passed": final_pass(found), **found, "parts": parts}
    public._write_json(report_path, result)
    _write_scores(args.out / f"scores-{args.phase}.csv", rows)
    print(json.dumps(result, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
