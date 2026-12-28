"""E5 retrieval comparison on the development split: the application's own MiniLM search
against a BM25 baseline, on the same published snapshot of notes and the same queries.

    MONGODB_URI=mongodb://localhost:27017/css_compass_m08cmp_scratch \\
        uv run python -m scripts.m08_compare.run --notes dev/resources.json \\
        --queries dev/retrieval_queries.csv --data-kind draft --out m08_dev_run

Needs `uv sync --group semantic` (the model is loaded directly; SEMANTIC_MODEL_ENABLED is not
read). The database named by MONGODB_URI must end in `_scratch` and must not exist yet: the
notes are published into it, indexed by `retrieval.sync()` and searched by
`retrieval.search()`, exactly as the assistant does, then the database is dropped (`--keep`
leaves it for inspection). The output folder must not exist; nothing is overwritten.

Systems, all on the same filtered pool and returning at most five distinct notes:
- `minilm`: the app's chunks and cosine search, run once per threshold.
- `bm25-note`: the D21 kit's BM25 over whole note bodies.
- `bm25-chunk`: the same BM25 over the app's chunks, best chunk per note.

Scopes: `topic` (the assistant's filter: the query's topic), `subject` and `all`. A topic
holds only a few notes, so recall there is easy; the wider scopes show how ranking copes
with more distractors. Cosine and BM25 thresholds are on different scales and never compared.
"""

import argparse
import csv
import hashlib
import json
import platform
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from bson import ObjectId

from app.ai.encoder import MiniLMEncoder, SentenceEncoder
from app.ai.errors import ModelUnavailableError
from app.db import get_client, get_db
from app.repositories import resource_chunks, resources
from app.services import retrieval
from scripts.m08_compare import bm25, metrics
from scripts.m08_compare.data import DataError, Note, Query, load_notes, load_queries

SYSTEMS = ("minilm", "bm25-note", "bm25-chunk")
SCOPES = ("topic", "subject", "all")
MINILM_GRID = tuple(round(i * 0.05, 2) for i in range(19))  # 0.00 to 0.90, includes 0.45
BM25_GRID = (0.0, 1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 8.0, 10.0, 12.0)  # the D21 kit's sweep
BANNERS = {
    "synthetic": "SYNTHETIC DEVELOPMENT OUTPUT. Made-up notes, queries and labels, for "
    "checking the tool only. Not evidence of retrieval quality.",
    "draft": "DEVELOPMENT OUTPUT ON DRAFT DATA. The notes and relevance labels are drafts "
    "that no person has reviewed. Not evidence of retrieval quality; do not change the "
    "app's threshold on it.",
    "ai-written": "TUNING SPLIT. Approved notes, but the queries and relevance labels were "
    "written by an AI (Claude), not by a person, and no person has reviewed them. Tuned on "
    "the same queries it reports, so not a held-out result.",
    "reviewed": "DEVELOPMENT SPLIT, EXPLORATORY. Reviewed labels, but tuned on the same "
    "queries it reports, so not a held-out result.",
}
SUGGESTION_RULE = (
    "highest mean of Recall@5 and rejection; then higher MRR@5; then the threshold closest "
    "to the app's current one (lowest for BM25). Suggestion only, not applied."
)
DETAIL_COLUMNS = (
    "system",
    "scope",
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
)
SUMMARY_COLUMNS = (
    "system",
    "scope",
    "threshold",
    "recall5",
    "mrr5",
    "rejection",
    "false_refusal",
    "n_answerable",
    "n_unsupported",
    "max_pool",
)


def code_id(kind: str, code: str) -> ObjectId:
    """A fixed ObjectId for a subject, topic or note code, so runs are repeatable."""
    return ObjectId(hashlib.sha256(f"m08-compare:{kind}:{code}".encode()).hexdigest()[:24])


def publish(notes: Sequence[Note]) -> dict[ObjectId, str]:
    """Insert the notes as PUBLISHED resources (revision 1). Returns id -> note key."""
    documents = [
        {
            "_id": code_id("note", n.key),
            "type": n.type,
            "title": n.title,
            "subject_id": code_id("subject", n.subject),
            "topic_ids": [code_id("topic", t) for t in n.topics],
            "body_markdown": n.body_markdown,
            "status": "PUBLISHED",
            "revision": 1,
            "compare_key": n.key,
        }
        for n in notes
    ]
    get_db()["resources"].insert_many(documents, ordered=True)
    return {d["_id"]: d["compare_key"] for d in documents}


def _filters(scope: str, query: Query) -> dict[str, Any]:
    if scope == "topic":
        return {"topic_id": code_id("topic", query.topic)}
    if scope == "subject":
        return {"subject_id": code_id("subject", query.subject)}
    return {}


def _pool(filters: dict[str, Any]) -> dict[ObjectId, int]:
    """The searchable resources the app would consider (id -> revision)."""
    query: dict[str, Any] = {}
    if "topic_id" in filters:
        query["topic_ids"] = filters["topic_id"]
    if "subject_id" in filters:
        query["subject_id"] = filters["subject_id"]
    return {row["_id"]: row["revision"] for row in resources.find_searchable(query)}


@dataclass
class Run:
    summary: list[dict[str, Any]]
    detail: list[dict[str, Any]]
    info: dict[str, Any]


def _detail(system: str, scope: str, t: float, q: Query, o: metrics.Outcome) -> dict[str, Any]:
    return {
        "system": system,
        "scope": scope,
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
    }


def compare(notes: Sequence[Note], queries: Sequence[Query], encoder: SentenceEncoder) -> Run:
    """Publish, index and search in the current database; score every system and scope."""
    keys = publish(notes)
    report = retrieval.sync(encoder)
    current_hash = retrieval.model_hash(encoder)
    indexed = resource_chunks.indexed_versions(current_hash)
    unindexed = sorted(keys[i] for i in keys if indexed.get(i) != 1)
    if unindexed:
        raise DataError(f"notes without searchable chunks: {', '.join(unindexed)}")
    outcomes: dict[tuple[str, str, float], list[metrics.Outcome]] = {}
    detail: list[dict[str, Any]] = []
    pools: dict[str, int] = {}

    def record(system: str, scope: str, t: float, q: Query, ranked, pool: set[str]) -> None:
        o = metrics.outcome(q, [k for k, _ in ranked], [s for _, s in ranked], pool)
        outcomes.setdefault((system, scope, t), []).append(o)
        detail.append(_detail(system, scope, t, q, o))

    for scope in SCOPES:
        for q in queries:
            filters = _filters(scope, q)
            versions = _pool(filters)
            pool = {keys[i] for i in versions}
            pools[scope] = max(pools.get(scope, 0), len(pool))
            for t in MINILM_GRID:
                result = retrieval.search(q.text, threshold=t, encoder=encoder, **filters)
                ranked = [(keys[ObjectId(h.resource_id)], h.score) for h in result.hits]
                record("minilm", scope, t, q, ranked, pool)
            bodies = resources.find_searchable_bodies(list(versions))
            note_units = {keys[d["_id"]]: [d["body_markdown"]] for d in bodies}
            chunk_units: dict[str, list[str]] = {}
            for chunk in resource_chunks.find_for_resources(versions, current_hash):
                chunk_units.setdefault(keys[chunk["resource_id"]], []).append(chunk["text"])
            for system, units in (("bm25-note", note_units), ("bm25-chunk", chunk_units)):
                ranked = bm25.rank(q.text, units, limit=metrics.LIMIT)
                for t in BM25_GRID:
                    kept = [(k, round(s, 4)) for k, s in ranked if s >= t]
                    record(system, scope, t, q, kept, pool)

    summary = [
        {"system": system, "scope": scope, "threshold": t, **metrics.summary(rows)}
        for (system, scope, t), rows in outcomes.items()
    ]
    info = {
        "notes": len(notes),
        "chunks": report.chunks,
        "queries": len(queries),
        "answerable": sum(q.answerable for q in queries),
        "unsupported": sum(not q.answerable for q in queries),
        "families": len({q.family_id for q in queries}),
        "largest_pool": pools,
        "model_hash": current_hash,
        "encoder_model_id": encoder.model_id,
    }
    return Run(summary, detail, info)


def suggestions(summary: Sequence[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for system in SYSTEMS:
        current = retrieval.DEFAULT_THRESHOLD if system == "minilm" else None
        for scope in SCOPES:
            rows = [r for r in summary if r["system"] == system and r["scope"] == scope]
            best = metrics.suggest(rows, current)
            if best is not None:
                out.append(best)
    return out


def _write_csv(path: Path, columns: Sequence[str], rows: Sequence[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(columns), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _scripts_digest() -> str:
    folder = Path(__file__).resolve().parent
    digest = hashlib.sha256()
    for path in sorted(folder.glob("*.py")):
        digest.update(path.name.encode() + b"\0" + path.read_bytes())
    digest.update(Path(retrieval.__file__).read_bytes())  # the app's search code too
    return digest.hexdigest()


def manifest(args: argparse.Namespace, run: Run, encoder: SentenceEncoder) -> dict[str, Any]:
    from scripts.m05_compare.export import _git_commit, _minilm_versions

    model = _minilm_versions() if isinstance(encoder, MiniLMEncoder) else {}
    return {
        "notice": BANNERS[args.data_kind],
        "data_kind": args.data_kind,
        "split": "DEV",
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "inputs": {
            "notes": {"file": args.notes.name, "sha256": _sha256(args.notes)},
            "queries": {"file": args.queries.name, "sha256": _sha256(args.queries)},
        },
        "counts": run.info,
        "app": {
            "threshold_in_use": retrieval.DEFAULT_THRESHOLD,
            "chunk_tokens": retrieval.CHUNK_TOKENS,
            "chunker_version": retrieval.CHUNKER_VERSION,
            "max_results": retrieval.MAX_RESULTS,
        },
        "model": {"encoder_model_id": encoder.model_id, **model},
        "bm25": {"k1": bm25.K1, "b": bm25.B, "tokens": bm25.TOKEN.pattern},
        "grids": {"minilm": list(MINILM_GRID), "bm25": list(BM25_GRID)},
        "suggestion_rule": SUGGESTION_RULE,
        "suggestions": suggestions(run.summary),
        "scripts_sha256": _scripts_digest(),
        "git_commit": _git_commit(),
        "python": platform.python_version(),
    }


def _scratch_database() -> None:
    database = get_db()
    if not database.name.endswith("_scratch"):
        raise DataError("MONGODB_URI must name a database ending in _scratch")
    if database.list_collection_names():
        raise DataError(f"database {database.name} is not empty; give a new _scratch name")


def _print(run: Run, picks: Sequence[dict[str, Any]], notice: str) -> None:
    print(notice)
    info = run.info
    print(
        f"{info['queries']} queries ({info['unsupported']} unsupported), {info['notes']} notes, "
        f"{info['chunks']} chunks, largest pool {info['largest_pool']}"
    )
    current = [
        r
        for r in run.summary
        if r["system"] == "minilm" and r["threshold"] == retrieval.DEFAULT_THRESHOLD
    ]
    for label, rows in (("At the app's threshold", current), ("DEV suggestion", picks)):
        print(label)
        for r in rows:
            print(
                f"  {r['system']:<11} {r['scope']:<8} t={r['threshold']:<5} "
                f"Recall@5={r['recall5']} MRR@5={r['mrr5']} rejection={r['rejection']} "
                f"false_refusal={r['false_refusal']} "
                f"(n={r['n_answerable']}+{r['n_unsupported']})"
            )


def main(argv: list[str] | None = None, encoder: SentenceEncoder | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.m08_compare.run")
    parser.add_argument("--notes", type=Path, required=True)
    parser.add_argument("--queries", type=Path, required=True)
    parser.add_argument("--data-kind", choices=sorted(BANNERS), required=True)
    parser.add_argument("--out", type=Path, required=True, help="a new folder")
    parser.add_argument("--keep", action="store_true", help="keep the scratch database")
    args = parser.parse_args(argv)
    try:
        notes = load_notes(args.notes)
        queries = load_queries(args.queries, notes)
        if args.out.exists():
            raise DataError(f"{args.out} exists; nothing is overwritten")
        _scratch_database()
        encoder = encoder or MiniLMEncoder()
    except (DataError, ModelUnavailableError) as exc:
        print(f"Not run: {exc}", file=sys.stderr)
        return 2
    database = get_db().name
    try:
        run = compare(notes, queries, encoder)
    except DataError as exc:
        print(f"Not run: {exc}", file=sys.stderr)
        return 2
    finally:
        if not args.keep:
            get_client().drop_database(database)
    args.out.mkdir(parents=True)
    _write_csv(args.out / "summary.csv", SUMMARY_COLUMNS, run.summary)
    _write_csv(args.out / "detail.csv", DETAIL_COLUMNS, run.detail)
    data = manifest(args, run, encoder)
    with (args.out / "manifest.json").open("x", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2)
        handle.write("\n")
    _print(run, data["suggestions"], data["notice"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
