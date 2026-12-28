"""Build the M08 search data: chunk every published resource and store its MiniLM vectors.

Run in backend/ (needs `uv sync --group semantic` and SEMANTIC_MODEL_ENABLED=true in .env):

    uv run python -m scripts.index_resources              # index new or changed resources
    uv run python -m scripts.index_resources --rebuild    # re-chunk everything
    uv run python -m scripts.index_resources --search "Lahore Resolution 1940" [--topic ID]

Safe to run again and again: unchanged resources are skipped, withdrawn ones are removed.
Run it after the seed and after publishing or withdrawing material.
"""

import argparse
import sys

from bson import ObjectId
from bson.errors import InvalidId

from app.ai.errors import ModelUnavailableError
from app.services import retrieval
from app.services.startup import prepare_database


def _object_id(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except InvalidId as exc:
        raise argparse.ArgumentTypeError(f"not an ObjectId: {value}") from exc


def _parse(argv: list[str] | None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(prog="python -m scripts.index_resources")
    parser.add_argument("--rebuild", action="store_true", help="re-chunk every resource")
    parser.add_argument("--search", metavar="QUERY", help="run one search and print the hits")
    parser.add_argument("--subject", type=_object_id, help="limit --search to a subject id")
    parser.add_argument("--topic", type=_object_id, help="limit --search to a topic id")
    return parser.parse_args(argv)


def _print_search(args: argparse.Namespace) -> None:
    result = retrieval.search(args.search, subject_id=args.subject, topic_id=args.topic)
    best = "none" if result.best_score is None else f"{result.best_score:.3f}"
    print(f"{result.status} (threshold {result.threshold}, best {best})")
    for hit in result.hits:
        excerpt = " ".join(hit.excerpt.split())[:120]
        print(f"  {hit.score:.3f}  {hit.title} [{hit.resource_id} #{hit.chunk_no}]  {excerpt}")


def main(argv: list[str] | None = None) -> None:
    args = _parse(argv)
    prepare_database()
    try:
        if args.search:
            _print_search(args)
            return
        report = retrieval.sync(rebuild=args.rebuild)
    except ModelUnavailableError as exc:
        sys.exit(f"Search data not built: {exc}")
    print(
        f"Indexed {len(report.indexed)} resources ({report.chunks} chunks), "
        f"{report.unchanged} unchanged, {report.removed} stale chunks removed."
    )


if __name__ == "__main__":
    main()
