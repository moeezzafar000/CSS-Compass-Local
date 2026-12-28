"""M05 matching on public, already marked answers: MiniLM beside TF-IDF.

    uv run python -m scripts.m05_public.run dev --data DIR --dataset mohler --out DIR
    uv run python -m scripts.m05_public.run test --data DIR --dataset mohler \\
        --lock lock-mohler.json --out DIR

The plan, written before any score, is `docs/experiments/M05-public-datasets.md`. `dev` tunes
on development answers and writes the lock. `test` checks that the scripts and the data are the
locked ones and that no result exists yet, then scores the test part once with the locked
settings. These are science and computer science answers, so nothing here is CSS accuracy, and
nothing in the app changes.

Needs `uv sync --group semantic --group experiments`. `scores-*.csv` holds ids and numbers, no
answer text.
"""

import argparse
import csv
import dataclasses
import hashlib
import json
import sys
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np

from app.ai import text_windows
from app.ai.encoder import SentenceEncoder
from app.schemas.rubrics import Concept
from app.services import answer_checks
from app.services import semantic_evaluation as m05
from scripts.m05_compare import metrics
from scripts.m05_compare.export import EXPORT_CONFIG, _minilm_versions
from scripts.m05_compare.tfidf import TfidfEncoder

NOTICE = (
    "Public science and computer science answers. Not CSS answers, not CSS accuracy. One label "
    "or mark per answer, so each reference answer is treated as one key point."
)
DATASETS = ("scientsbank", "mohler")
SEED, DRAWS = 2027, 2000
APP = (m05.DEFAULT_CONFIG.t_low, m05.DEFAULT_CONFIG.t_high)
METHODS = metrics.METHODS  # ("tfidf", "minilm")
# The input checks were written for long answers. The main view switches them off.
NO_CHECKS = answer_checks.CheckLimits(
    min_words_for_index=0,
    max_verbless_share=1.0,
    min_distinct_ratio=0.0,
    max_rubric_word_share=1.0,
    max_sentence_repeats=10**9,
)
CONFIG = dataclasses.replace(EXPORT_CONFIG, config_id="m05-public-raw", checks=NO_CHECKS)


@dataclass(frozen=True)
class Row:
    id: str
    part: str
    question: str
    value: int
    refused: bool  # the app's own input checks would refuse this answer
    score: dict[str, float | None]
    negation: dict[str, bool]
    mark: float | None = None
    marker1: float | None = None
    marker2: float | None = None


def _concept(item: dict[str, Any], aliases: list[str]) -> Concept:
    # model_construct: the schema wants an alias of at most 200 characters, and the reference
    # answer is already the target.
    return Concept.model_construct(
        id="REF",
        description=item["reference"],
        aliases=aliases,
        weight=1.0,
        resource_ids=[],
        caution_rules=[],
    )


def score_items(items: Sequence[dict[str, Any]], encoders: dict[str, SentenceEncoder]) -> list[Row]:
    """Both similarities for every answer, from the application's evaluator."""
    rows = []
    for item in items:
        rubric = {
            "question_type": "DESCRIPTIVE",
            "concepts": [_concept(item, [])],
            "concepts_hash": hashlib.sha256(item["reference"].encode()).hexdigest(),
        }
        score: dict[str, float | None] = {}
        negation = {}
        for method in METHODS:
            result = m05.evaluate_answer(
                item["answer"], rubric, "PA", encoder=encoders[method], config=CONFIG
            )
            found = result.concepts[0]
            score[method] = found.similarity
            negation[method] = m05.NEGATION_RULE_ID in found.caution_rule_ids
        text = item["answer"]
        blocking, _ = answer_checks.check(
            text,
            text_windows.analyse(text) if text.strip() else None,
            [_concept(item, [item["reference"]])],
            m05.DEFAULT_CONFIG.checks,
        )
        rows.append(
            Row(
                item["id"],
                item["part"],
                item["question"],
                item["value"],
                bool(blocking),
                score,
                negation,
                item.get("mark"),
                item.get("marker1"),
                item.get("marker2"),
            )
        )
    return rows


def answers(rows: Sequence[Row], *, checks: bool = False, guard: bool = True) -> list[Any]:
    """Rows in the shape `m05_compare.metrics` scores."""
    out = []
    for r in rows:
        supported = not (checks and r.refused)
        concepts = {
            m: (
                metrics.ConceptRow(
                    "REF",
                    1.0,
                    r.value,
                    r.score[m] if supported else None,
                    False,
                    guard and r.negation[m],
                ),
            )
            for m in METHODS
        }
        out.append(metrics.Answer(r.id, "", r.question, r.question, "", supported, False, concepts))
    return out


def tune(rows: Sequence[Row], method: str, grid: str, floor: bool = True) -> dict[str, Any]:
    """The project's selection rule. `grid` names whose threshold grid is searched. Without
    `floor`, the same order of preference but no precision condition (plan, amendment 1)."""
    items = [
        dataclasses.replace(a, concepts={grid: a.concepts[method]})  # same rows, other grid
        for a in answers(rows)
    ]
    chosen = metrics.tune(items, grid)
    if not floor:
        best = max(chosen["grid"], key=metrics._order)
        return {"low": best["low"], "high": best["high"]}
    return {k: chosen[k] for k in ("low", "high", "qualified")}


def ranks(values: np.ndarray, weights: np.ndarray) -> np.ndarray:
    """Average ranks (ties share one) when value i occurs `weights[i]` times."""
    _, group = np.unique(values, return_inverse=True)
    size = np.bincount(group, weights=weights)
    return (np.cumsum(size) - size + (size + 1) / 2)[group]


def auc(score: np.ndarray, positive: np.ndarray, weights: np.ndarray) -> float:
    """Chance that a random positive scores above a random other answer (ties count half)."""
    pos, neg = weights[positive].sum(), weights[~positive].sum()
    if not pos or not neg:
        return float("nan")
    rank_sum = (ranks(score, weights) * weights)[positive].sum()
    return float((rank_sum - pos * (pos + 1) / 2) / (pos * neg))


def spearman(a: np.ndarray, b: np.ndarray, weights: np.ndarray) -> float:
    total = weights.sum()
    x, y = ranks(a, weights), ranks(b, weights)
    x, y = x - (x * weights).sum() / total, y - (y * weights).sum() / total
    spread = np.sqrt((weights * x * x).sum() * (weights * y * y).sum())
    return float((weights * x * y).sum() / spread) if spread else float("nan")


def _scores(rows: Sequence[Row], method: str) -> np.ndarray:
    return np.array([-1.0 if r.score[method] is None else r.score[method] for r in rows])


def _number(value: float) -> float | None:
    return None if np.isnan(value) else round(float(value), 4)


def _interval(values: np.ndarray) -> dict[str, Any]:
    valid = values[~np.isnan(values)]
    bounds = np.percentile(valid, (2.5, 97.5), method="inverted_cdf") if len(valid) else []
    return {"bounds": [round(float(b), 4) for b in bounds], "undefined_draws": DRAWS - len(valid)}


def question_weights(rows: Sequence[Row]) -> np.ndarray:
    """One row per draw: how often each answer's question was drawn."""
    questions, index = np.unique([f"{r.part}/{r.question}" for r in rows], return_inverse=True)
    rng = np.random.default_rng(SEED)
    k = len(questions)
    drawn = rng.multinomial(k, np.full(k, 1 / k), size=DRAWS)
    return drawn[:, index].astype(float)


def _statistics(
    rows: Sequence[Row], detected: dict[str, np.ndarray]
) -> dict[str, Callable[[np.ndarray], float]]:
    """Each measure as a function of answer weights, for the point value and the bootstrap."""
    positive = np.array([r.value == 2 for r in rows])
    out: dict[str, Callable[[np.ndarray], float]] = {}

    def add(method: str) -> None:
        hit, score = detected[method], _scores(rows, method)

        def rate(top: np.ndarray, *bottom: np.ndarray) -> Callable[[np.ndarray], float]:
            def value(w: np.ndarray) -> float:
                under = sum(w[b].sum() for b in bottom) / len(bottom)
                return w[top].sum() / under if under else float("nan")

            return value

        out[f"{method}_precision"] = rate(hit & positive, hit)
        out[f"{method}_recall"] = rate(hit & positive, positive)
        out[f"{method}_f1"] = rate(hit & positive, hit, positive)
        out[f"{method}_auc"] = lambda w: auc(score, positive, w)
        if rows[0].mark is not None:
            marks = np.array([r.mark for r in rows])
            out[f"{method}_spearman"] = lambda w: spearman(score, marks, w)

    for method in METHODS:
        add(method)
    return out


def intervals(rows: Sequence[Row], detected: dict[str, np.ndarray]) -> dict[str, Any]:
    """Point values and 95% intervals. Differences are MiniLM minus TF-IDF on equal draws."""
    draws = question_weights(rows)
    ones = np.ones(len(rows))
    out, samples = {}, {}
    for name, value in _statistics(rows, detected).items():
        samples[name] = np.array([value(w) for w in draws])
        out[name] = {"value": _number(value(ones)), **_interval(samples[name])}
    for name in ("precision", "recall", "f1", "auc", "spearman"):
        if f"minilm_{name}" in out:
            a, b = out[f"minilm_{name}"]["value"], out[f"tfidf_{name}"]["value"]
            difference = samples[f"minilm_{name}"] - samples[f"tfidf_{name}"]
            out[f"difference_{name}"] = {
                "value": None if a is None or b is None else round(a - b, 4),
                **_interval(difference),
            }
    return out


KEEP = ("tp", "fp", "fn", "tn", "precision", "recall", "f1", "quadratic_kappa", "matrix")


def at(
    rows: Sequence[Row], method: str, setting: dict[str, Any], **view: bool
) -> tuple[dict[str, Any], np.ndarray]:
    scored = metrics.score_answers(answers(rows, **view), method, setting["low"], setting["high"])
    result = {k: v for k, v in metrics.summary(scored).items() if k in KEEP}
    return result, np.array([s.pairs[0][1] == metrics.DETECTED for s in scored])


def always_detected(rows: Sequence[Row]) -> dict[str, float]:
    share = sum(r.value == 2 for r in rows) / len(rows)
    return {"precision": share, "recall": 1.0, "f1": 2 * share / (1 + share)}


def markers(rows: Sequence[Row]) -> dict[str, Any] | None:
    """The two Mohler markers against each other, with the same cut-offs."""
    if rows[0].marker1 is None:
        return None
    from scripts.m05_public.prepare import mohler_value

    pairs = [(mohler_value(r.marker1), mohler_value(r.marker2)) for r in rows]
    scored = [metrics.Scored(r.question, "", False, None, (p,)) for r, p in zip(rows, pairs)]  # noqa: B905
    summary = metrics.summary(scored)
    return {
        "same_value_2_or_not": sum((a == 2) == (b == 2) for a, b in pairs) / len(pairs),
        "f1": summary["f1"],
        "quadratic_kappa": summary["quadratic_kappa"],
        "spearman": _number(
            spearman(
                np.array([r.marker1 for r in rows]),
                np.array([r.marker2 for r in rows]),
                np.ones(len(rows)),
            )
        ),
    }


def report(rows: Sequence[Row], settings: dict[str, Any], *, views: bool) -> dict[str, Any]:
    """Every planned measure for one group of answers."""
    main, detected = {}, {}
    for method in METHODS:
        main[method], detected[method] = at(rows, method, settings["main_grid"][method])
    out = {
        "answers": len(rows),
        "questions": len({(r.part, r.question) for r in rows}),
        "values": {str(v): sum(r.value == v for r in rows) for v in (2, 1, 0)},
        "main_grid": main,
        "always_detected": always_detected(rows),
        "minilm_app_setting": at(rows, "minilm", {"low": APP[0], "high": APP[1]})[0],
        "intervals": intervals(rows, detected),
        "markers": markers(rows),
    }
    if views:
        for name in ("equal_grid", "best_f1"):
            found = {m: at(rows, m, settings[name][m]) for m in METHODS}
            out[name] = {m: r for m, (r, _) in found.items()}
            out[f"{name}_intervals"] = intervals(rows, {m: d for m, (_, d) in found.items()})
        out["input_checks_on"] = {
            "refused": sum(r.refused for r in rows),
            **{m: at(rows, m, settings["main_grid"][m], checks=True)[0] for m in METHODS},
        }
        out["negation_guard_off"] = {
            m: at(rows, m, settings["main_grid"][m], guard=False)[0] for m in METHODS
        }
    return out


def _load(folder: Path, dataset: str, split: str) -> list[dict[str, Any]]:
    return json.loads((folder / f"{dataset}_{split}.json").read_text(encoding="utf-8"))


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def scripts_digest() -> str:
    here = Path(__file__).resolve().parent
    files = [here / "run.py", here / "prepare.py"]
    files += [here.parent / "m05_compare" / n for n in ("metrics.py", "tfidf.py", "export.py")]
    return hashlib.sha256("".join(_digest(f) for f in files).encode()).hexdigest()


def build_encoders(
    folder: Path, dataset: str, minilm: SentenceEncoder
) -> tuple[dict[str, SentenceEncoder], str]:
    """TF-IDF sees every reference answer and the development answers, never a test answer."""
    dev, test = _load(folder, dataset, "dev"), _load(folder, dataset, "test")
    references = sorted({i["reference"] for i in dev} | {i["reference"] for i in test})
    corpus = references + [i["answer"] for i in dev]
    tfidf = TfidfEncoder(corpus, minilm.count_tokens, minilm.max_tokens)
    return {"tfidf": tfidf, "minilm": minilm}, tfidf.vocabulary_sha256


def _write_scores(path: Path, rows: Sequence[Row]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            ["id", "part", "question", "value", "mark", "refused"]
            + [f"{m}_{k}" for m in METHODS for k in ("score", "negation")]
        )
        for r in rows:
            cells = [c for m in METHODS for c in (r.score[m], int(r.negation[m]))]
            writer.writerow([r.id, r.part, r.question, r.value, r.mark, int(r.refused), *cells])


def _write_json(path: Path, data: dict[str, Any]) -> None:
    with path.open("x", encoding="utf-8") as handle:  # never overwrite a lock or a result
        json.dump(data, handle, indent=2)
        handle.write("\n")


def run_dev(folder: Path, dataset: str, out: Path, minilm: SentenceEncoder) -> dict[str, Any]:
    lock_path, report_path = out / f"lock-{dataset}.json", out / f"dev-{dataset}.json"
    for path in (lock_path, report_path):
        if path.exists():
            raise SystemExit(f"{path} exists; nothing is overwritten")
    encoders, vocabulary = build_encoders(folder, dataset, minilm)
    rows = score_items(_load(folder, dataset, "dev"), encoders)
    settings = {
        "main_grid": {m: tune(rows, m, m) for m in METHODS},
        "equal_grid": {m: tune(rows, m, "tfidf") for m in METHODS},
        "best_f1": {m: tune(rows, m, "tfidf", floor=False) for m in METHODS},
    }
    lock = {
        "notice": NOTICE,
        "dataset": dataset,
        "settings": settings,
        "data_sha256": {s: _digest(folder / f"{dataset}_{s}.json") for s in ("dev", "test")},
        "scripts_sha256": scripts_digest(),
        "tfidf_vocabulary_sha256": vocabulary,
        "minilm": _minilm_versions(),
    }
    out.mkdir(parents=True, exist_ok=True)
    result = {"notice": NOTICE, "phase": "development", "dataset": dataset, "settings": settings}
    result["results"] = {"dev": report(rows, settings, views=True)}
    _write_json(lock_path, lock)
    _write_json(report_path, result)
    _write_scores(out / f"scores-dev-{dataset}.csv", rows)
    return result


def run_test(
    folder: Path, dataset: str, lock_path: Path, out: Path, minilm: SentenceEncoder
) -> dict[str, Any]:
    report_path = out / f"test-{dataset}.json"
    if report_path.exists():
        raise SystemExit(f"{report_path} exists; the first test result is kept")
    lock = json.loads(lock_path.read_text(encoding="utf-8"))
    if lock["dataset"] != dataset:
        raise SystemExit("the lock is for another dataset")
    if lock["scripts_sha256"] != scripts_digest():
        raise SystemExit("a script changed since the lock")
    for split, digest in lock["data_sha256"].items():
        if _digest(folder / f"{dataset}_{split}.json") != digest:
            raise SystemExit(f"the {split} data changed since the lock")
    encoders, vocabulary = build_encoders(folder, dataset, minilm)
    if vocabulary != lock["tfidf_vocabulary_sha256"]:
        raise SystemExit("the TF-IDF vocabulary differs from the lock")
    rows = score_items(_load(folder, dataset, "test"), encoders)
    settings = lock["settings"]
    groups = {"main": [r for r in rows if r.part != "test-ua"]}
    if dataset == "scientsbank":
        groups |= {p: [r for r in rows if r.part == p] for p in ("test-uq", "test-ud", "test-ua")}
    result = {
        "notice": NOTICE,
        "phase": "test",
        "dataset": dataset,
        "lock_sha256": _digest(lock_path),
        "settings": settings,
        "results": {n: report(g, settings, views=n == "main") for n, g in groups.items()},
    }
    out.mkdir(parents=True, exist_ok=True)
    _write_json(report_path, result)
    _write_scores(out / f"scores-test-{dataset}.csv", rows)
    return result


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("phase", choices=("dev", "test"))
    parser.add_argument("--data", type=Path, required=True, help="output folder of prepare")
    parser.add_argument("--dataset", choices=DATASETS, required=True)
    parser.add_argument("--lock", type=Path, help="needed for test")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    if (args.phase == "test") != (args.lock is not None):
        parser.error("test needs --lock, and dev takes none")
    from app.ai.encoder import MiniLMEncoder

    minilm = MiniLMEncoder()
    if args.phase == "dev":
        result = run_dev(args.data, args.dataset, args.out, minilm)
    else:
        result = run_test(args.data, args.dataset, args.lock, args.out, minilm)
    for name, group in result["results"].items():
        shown = {k: (v["value"], v["bounds"]) for k, v in group["intervals"].items()}
        print(name, group["answers"], json.dumps(shown, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
