"""One-off held-out check of the assistant's refusal limit (M08, decision D42).

    MONGODB_URI=mongodb://localhost:27017/css_compass_m08tune_heldout_scratch \\
        uv run python -m scripts.m08_compare.heldout --notes notes.json \\
        --queries heldout_queries.csv --sha256 <locked hash> --candidate 0.40 --out heldout_run

The threshold is chosen on the tuning split with `run.py`. This command then scores only two
thresholds, the app's current one and that candidate, on TEST queries that were locked
(their SHA-256 written down) before tuning began, with the app's own `retrieval.sync()` and
`retrieval.search()` in the topic scope the assistant uses. It never scores a grid, so the
held-out queries cannot be used to pick a threshold.

The adoption rule was written before any run (ADOPTION_RULE). The command only reports the
verdict; changing `retrieval.DEFAULT_THRESHOLD` is a separate, reviewed code change.
"""

import argparse
import json
import sys
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bson import ObjectId

from app.ai.encoder import MiniLMEncoder, SentenceEncoder
from app.ai.errors import ModelUnavailableError
from app.db import get_client, get_db
from app.repositories import resource_chunks, resources
from app.services import retrieval
from scripts.m08_compare import metrics
from scripts.m08_compare.data import DataError, Note, Query, load_notes, load_queries
from scripts.m08_compare.run import (
    _scratch_database,
    _scripts_digest,
    _sha256,
    _write_csv,
    code_id,
    publish,
)

MIN_GAIN = 0.05
MAX_FALSE_REFUSAL = 0.25
ADOPTION_RULE = (
    "Adopt the candidate only if it differs from the current threshold, its held-out balanced "
    f"score (mean of Recall@5 and rejection) is at least {MIN_GAIN} higher than the current "
    f"threshold's, and its held-out false refusal rate is at most {MAX_FALSE_REFUSAL}. "
    "Otherwise keep the current threshold."
)
NOTICE = (
    "HELD-OUT CHECK, RUN ONCE. Approved notes; the queries and relevance labels were written by "
    "an AI (Claude), not by a person, and no person has reviewed them. Agreement with AI "
    "labels, not a human-judged result."
)
DETAIL_COLUMNS = (
    "threshold",
    "query_id",
    "family_id",
    "answerable",
    "pool_size",
    "returned_keys",
    "scores",
    "recall5",
    "rr5",
    "correct_rejection",
    "refused",
)


def balanced(row: dict[str, Any]) -> float:
    return round((row["recall5"] + row["rejection"]) / 2, 4)


def verdict(current: dict[str, Any], candidate: dict[str, Any]) -> dict[str, Any]:
    """Apply ADOPTION_RULE to the two held-out summary rows."""
    gain = round(balanced(candidate) - balanced(current), 4)
    adopt = (
        candidate["threshold"] != current["threshold"]
        and gain >= MIN_GAIN
        and candidate["false_refusal"] <= MAX_FALSE_REFUSAL
    )
    return {
        "current_balanced": balanced(current),
        "candidate_balanced": balanced(candidate),
        "gain": gain,
        "adopt": adopt,
    }


def paired(detail: Sequence[dict[str, Any]], current: float, candidate: float) -> dict[str, int]:
    """Queries each threshold got right and the other got wrong (right = answered with a
    relevant note for an answerable query, refused for an unsupported one)."""

    def right(row: dict[str, Any]) -> bool:
        if row["answerable"]:
            return row["recall5"] not in ("", 0, 0.0)
        return row["correct_rejection"] == 1

    by = {
        t: {r["query_id"]: right(r) for r in detail if r["threshold"] == t}
        for t in (current, candidate)
    }
    ids = by[current].keys()
    return {
        "only_current_right": sum(by[current][q] and not by[candidate][q] for q in ids),
        "only_candidate_right": sum(by[candidate][q] and not by[current][q] for q in ids),
        "both_right": sum(by[current][q] and by[candidate][q] for q in ids),
        "both_wrong": sum(not by[current][q] and not by[candidate][q] for q in ids),
    }


def check(
    notes: Sequence[Note],
    queries: Sequence[Query],
    thresholds: Sequence[float],
    encoder: SentenceEncoder,
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], dict[str, Any]]:
    """Publish, index and search in the topic scope at the given thresholds only."""
    keys = publish(notes)
    report = retrieval.sync(encoder)
    current_hash = retrieval.model_hash(encoder)
    indexed = resource_chunks.indexed_versions(current_hash)
    unindexed = sorted(keys[i] for i in keys if indexed.get(i) != 1)
    if unindexed:
        raise DataError(f"notes without searchable chunks: {', '.join(unindexed)}")
    detail: list[dict[str, Any]] = []
    outcomes: dict[float, list[metrics.Outcome]] = {t: [] for t in thresholds}
    for q in queries:
        topic_id = code_id("topic", q.topic)
        pool = {keys[row["_id"]] for row in resources_in_topic(topic_id)}
        for t in thresholds:
            result = retrieval.search(q.text, topic_id=topic_id, threshold=t, encoder=encoder)
            ranked = [(keys[ObjectId(h.resource_id)], h.score) for h in result.hits]
            o = metrics.outcome(q, [k for k, _ in ranked], [s for _, s in ranked], pool)
            outcomes[t].append(o)
            detail.append(
                {
                    "threshold": t,
                    "query_id": q.query_id,
                    "family_id": q.family_id,
                    "answerable": int(q.answerable),
                    "pool_size": o.pool_size,
                    "returned_keys": ";".join(o.returned),
                    "scores": ";".join(f"{s:.4f}" for s in o.scores),
                    "recall5": "" if o.recall5 is None else round(o.recall5, 4),
                    "rr5": "" if o.rr5 is None else round(o.rr5, 4),
                    "correct_rejection": "" if o.correct_rejection is None else o.correct_rejection,
                    "refused": int(o.refused),
                }
            )
    summary = [{"threshold": t, **metrics.summary(rows)} for t, rows in outcomes.items()]
    info = {"notes": len(notes), "chunks": report.chunks, "model_hash": current_hash}
    return summary, detail, info


def resources_in_topic(topic_id: ObjectId) -> list[dict[str, Any]]:
    return list(resources.find_searchable({"topic_ids": topic_id}))


def main(argv: list[str] | None = None, encoder: SentenceEncoder | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.m08_compare.heldout")
    parser.add_argument("--notes", type=Path, required=True)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--sha256", required=True, help="the hash locked before tuning")
    parser.add_argument("--candidate", type=float, required=True, help="the tuned threshold")
    parser.add_argument("--out", type=Path, required=True, help="a new folder")
    args = parser.parse_args(argv)
    current = retrieval.DEFAULT_THRESHOLD
    try:
        if _sha256(args.queries) != args.sha256:
            raise DataError("the held-out file does not match the locked hash")
        if not 0.0 <= args.candidate < 1.0:
            raise DataError("the candidate must be between 0 and 1")
        notes = load_notes(args.notes)
        queries = load_queries(args.queries, notes, split="TEST")
        if args.out.exists():
            raise DataError(f"{args.out} exists; nothing is overwritten")
        _scratch_database()
        encoder = encoder or MiniLMEncoder()
    except (DataError, ModelUnavailableError) as exc:
        print(f"Not run: {exc}", file=sys.stderr)
        return 2
    thresholds = sorted({current, round(args.candidate, 2)})
    database = get_db().name
    try:
        summary, detail, info = check(notes, queries, thresholds, encoder)
    except DataError as exc:
        print(f"Not run: {exc}", file=sys.stderr)
        return 2
    finally:
        get_client().drop_database(database)
    rows = {r["threshold"]: r for r in summary}
    candidate = round(args.candidate, 2)
    result = verdict(rows[current], rows[candidate])
    args.out.mkdir(parents=True)
    _write_csv(args.out / "summary.csv", ("threshold", *metrics_columns()), summary)
    _write_csv(args.out / "detail.csv", DETAIL_COLUMNS, detail)
    manifest = {
        "notice": NOTICE,
        "split": "TEST",
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "inputs": {
            "notes": {"file": args.notes.name, "sha256": _sha256(args.notes)},
            "queries": {"file": args.queries.name, "sha256": args.sha256},
        },
        "counts": {
            **info,
            "queries": len(queries),
            "answerable": sum(q.answerable for q in queries),
            "unsupported": sum(not q.answerable for q in queries),
            "families": len({q.family_id for q in queries}),
        },
        "scope": "topic",
        "current_threshold": current,
        "candidate_threshold": candidate,
        "adoption_rule": ADOPTION_RULE,
        "verdict": result,
        "paired": paired(detail, current, candidate),
        "scripts_sha256": _scripts_digest(),
        "encoder_model_id": encoder.model_id,
    }
    with (args.out / "manifest.json").open("x", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
        handle.write("\n")
    print(NOTICE)
    for t in thresholds:
        r = rows[t]
        print(
            f"  t={t:<5} Recall@5={r['recall5']} MRR@5={r['mrr5']} rejection={r['rejection']} "
            f"false_refusal={r['false_refusal']} balanced={balanced(r)} "
            f"(n={r['n_answerable']}+{r['n_unsupported']})"
        )
    print(f"Paired: {manifest['paired']}")
    chosen = candidate if result["adopt"] else current
    print(f"Verdict: {'adopt' if result['adopt'] else 'keep'} {chosen}")
    return 0


def metrics_columns() -> tuple[str, ...]:
    return (
        "recall5",
        "mrr5",
        "rejection",
        "false_refusal",
        "n_answerable",
        "n_unsupported",
        "max_pool",
    )


if __name__ == "__main__":
    sys.exit(main())
