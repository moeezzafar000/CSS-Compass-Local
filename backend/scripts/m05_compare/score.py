"""Score a joined export (labels included): E1 TF-IDF, E2 MiniLM, E3 abstention.

    uv run python -m scripts.m05_compare.score dev joined_dev.csv --lock lock.json \\
        --report dev_report.json --data-kind synthetic
    uv run python -m scripts.m05_compare.score test joined_test.csv --lock lock.json \\
        --report final_report.json --data-kind real --frozen

`dev` tunes each method's thresholds on the development split only (SRS 6.8 grids and
selection rule) and writes a lock file. `test` reuses the lock unchanged, checks that the
script is the one that wrote the lock and that no response, author, prompt or family crosses
the split, and scores once. Neither command overwrites a file, and neither changes anything
in the application: the numeric index stays off whatever the result.

`--data-kind synthetic` labels every output as synthetic development output, which is not
accuracy evidence. Only consented human answers with independent human labels are `real`.
"""

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from scripts.m05_compare import dataset
from scripts.m05_compare.dataset import DatasetError, require
from scripts.m05_compare.metrics import METHODS, bootstrap, by_subject, score_answers, tune

SEED = 2027  # D24.1 proposed seed
GATE = {"precision": 0.80, "recall": 0.60, "eligibility": 0.60}  # NFR-12
BANNERS = {
    "synthetic": "SYNTHETIC DEVELOPMENT OUTPUT. Made-up answers and made-up labels, for "
    "checking the tools only. Not accuracy evidence, and not to be reported as a result.",
    "real": "Peer-labelled pilot data. Peer labels, not expert CSS validation.",
}


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_json(path: Path, data: dict[str, Any]) -> None:
    with path.open("x", encoding="utf-8") as handle:  # never overwrite a lock or a report
        json.dump(data, handle, indent=2)
        handle.write("\n")


def _methods_report(answers: list[dataset.Answer], settings: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for method in METHODS:
        low, high = settings[method]["low"], settings[method]["high"]
        out[method] = by_subject(score_answers(answers, method, low, high))
    low, high = settings["minilm"]["low"], settings["minilm"]["high"]
    out["minilm_without_uncertainty_abstention"] = by_subject(
        score_answers(answers, "minilm", low, high, abstain=False)
    )
    return out


def run_dev(args: argparse.Namespace) -> dict[str, Any]:
    for path in (args.lock, args.report):
        require(not path.exists(), f"{path} exists; nothing is overwritten")
    answers = dataset.load(args.csv, "DEV")
    checks = dataset.protocol_checks(answers, "DEV")
    require(not args.protocol or all(checks.values()), f"D24.1 design not met: {checks}")
    tuned = {method: tune(answers, method) for method in METHODS}
    lock = {
        "version": 1,
        "data_kind": args.data_kind,
        "dev_sha256": digest(args.csv),
        "script_sha256": _scripts_digest(),
        "ids": dataset.ids(answers),
        "methods": {m: {k: tuned[m][k] for k in ("low", "high", "qualified")} for m in METHODS},
    }
    _write_json(args.lock, lock)
    report = {
        "notice": BANNERS[args.data_kind],
        "phase": "DEV",
        "data_kind": args.data_kind,
        "protocol_checks": checks,
        "selected": lock["methods"],
        "results_at_selected": _methods_report(answers, lock["methods"]),
        "grids": {m: tuned[m]["grid"] for m in METHODS},
        "index": "unchanged: the application's numeric index stays off",
    }
    _write_json(args.report, report)
    return report


def run_test(args: argparse.Namespace) -> dict[str, Any]:
    require(args.frozen, "review and freeze the development lock, then pass --frozen")
    require(not args.report.exists(), f"{args.report} exists; the first result is kept")
    lock = json.loads(args.lock.read_text(encoding="utf-8"))
    require(
        lock["script_sha256"] == _scripts_digest(), "the scoring scripts changed since the lock"
    )
    require(lock["data_kind"] == args.data_kind, "data kind differs from the development lock")
    answers = dataset.load(args.csv, "TEST")
    checks = dataset.protocol_checks(answers, "TEST")
    require(not args.protocol or all(checks.values()), f"D24.1 design not met: {checks}")
    for key, values in dataset.ids(answers).items():
        overlap = set(values) & set(lock["ids"][key])
        require(not overlap, f"{key} cross the split: {sorted(overlap)[:5]}")
    settings = lock["methods"]
    results = _methods_report(answers, settings)
    intervals = bootstrap(
        score_answers(answers, "tfidf", settings["tfidf"]["low"], settings["tfidf"]["high"]),
        score_answers(answers, "minilm", settings["minilm"]["low"], settings["minilm"]["high"]),
        seed=SEED,
    )
    best = results["minilm"]["all"]
    gate = {
        "dev_condition_met": bool(settings["minilm"]["qualified"]),
        "precision": best["precision"] is not None and best["precision"] >= GATE["precision"],
        "recall": best["recall"] is not None and best["recall"] >= GATE["recall"],
        "eligibility": best["eligibility"] is not None
        and best["eligibility"] >= GATE["eligibility"],
        "design": all(checks.values()),
    }
    report = {
        "notice": BANNERS[args.data_kind],
        "phase": "TEST",
        "data_kind": args.data_kind,
        "test_sha256": digest(args.csv),
        "lock_sha256": digest(args.lock),
        "protocol_checks": checks,
        "settings": settings,
        "results": results,
        "intervals": intervals,
        "gate_conditions": gate,
        "gate_conditions_all_met": all(gate.values()) and args.data_kind == "real",
        "index": "unchanged: enabling the index is a separate, signed-off code change",
    }
    _write_json(args.report, report)
    return report


def _scripts_digest() -> str:
    """One hash over the scoring code, so a TEST run proves it used the locked code."""
    here = Path(__file__).resolve().parent
    h = hashlib.sha256()
    for name in ("metrics.py", "dataset.py", "score.py"):
        h.update(name.encode() + b"\0" + (here / name).read_bytes())
    return h.hexdigest()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.m05_compare.score")
    parser.add_argument("phase", choices=["dev", "test"])
    parser.add_argument("csv", type=Path, help="joined export with gold labels")
    parser.add_argument("--lock", type=Path, required=True)
    parser.add_argument("--report", type=Path, required=True)
    parser.add_argument("--data-kind", choices=sorted(BANNERS), required=True)
    parser.add_argument("--frozen", action="store_true", help="test phase: the lock is reviewed")
    parser.add_argument("--protocol", action="store_true", help="enforce the D24.1 design")
    args = parser.parse_args(argv)
    try:
        report = run_dev(args) if args.phase == "dev" else run_test(args)
    except (DatasetError, FileExistsError) as exc:
        print(f"Not scored: {exc}", file=sys.stderr)
        return 2
    print(report["notice"])
    print(f"Report written to {args.report}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
