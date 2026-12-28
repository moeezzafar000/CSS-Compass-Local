"""Join human labels to an export, and measure agreement between two markers.

    uv run python -m scripts.m05_compare.labels join export.csv labels.csv --out joined.csv
    uv run python -m scripts.m05_compare.labels agree primary.csv second.csv

A labels file has `response_id,concept_id,label` with label 0 (missing or incorrect),
1 (partial or uncertain) or 2 (sufficiently expressed). The join runs where the labels are
kept, with the research custodian; neither the labels nor the joined file go into Git.

`agree` reports exact agreement, the quadratic weighted kappa (SRS 6.8) and the 3 x 3 table
on the pairs the second marker labelled, which must all have a first label. `--protocol`
also requires the D24.1 counts: 720 first and 288 second judgements.
"""

import argparse
import csv
import json
import sys
from collections import Counter
from pathlib import Path

from scripts.m05_compare.dataset import DatasetError, read_rows, require, write_rows
from scripts.m05_compare.metrics import quadratic_kappa, ratio


def read_labels(path: Path) -> dict[tuple[str, str], int]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        rows = list(csv.DictReader(handle))
    labels: dict[tuple[str, str], int] = {}
    for n, row in enumerate(rows, start=2):
        key = ((row.get("response_id") or "").strip(), (row.get("concept_id") or "").strip())
        value = (row.get("label") or "").strip()
        require(all(key), f"{path.name} line {n}: response_id and concept_id are needed")
        require(value in ("0", "1", "2"), f"{path.name} line {n}: label must be 0, 1 or 2")
        require(key not in labels, f"{path.name} line {n}: {key} is labelled twice")
        labels[key] = int(value)
    return labels


def join(export: Path, labels_path: Path, out: Path) -> int:
    rows = read_rows(export)
    labels = read_labels(labels_path)
    keys = {(r["response_id"], r["concept_id"]) for r in rows}
    missing = sorted(keys - labels.keys())
    extra = sorted(labels.keys() - keys)
    require(not missing, f"{len(missing)} concept decisions have no label, e.g. {missing[:3]}")
    require(not extra, f"{len(extra)} labels match no exported row, e.g. {extra[:3]}")
    for row in rows:
        require(row["gold"] == "", "the export already has gold labels")
        row["gold"] = str(labels[row["response_id"], row["concept_id"]])
    write_rows(out, rows)
    return len(rows)


def agreement(primary: Path, second: Path, protocol: bool = False) -> dict:
    a, b = read_labels(primary), read_labels(second)
    require(b.keys() <= a.keys(), "every second label needs a first label for the same item")
    if protocol:
        require(len(a) == 720 and len(b) == 288, "D24.1 needs 720 first and 288 second labels")
    pairs = Counter((a[k], b[k]) for k in b)
    return {
        "pairs": len(b),
        "exact_agreement": ratio(sum(pairs[i, i] for i in range(3)), len(b)),
        "quadratic_kappa": quadratic_kappa(pairs),
        "matrix_first_by_second": [[pairs[i, j] for j in range(3)] for i in range(3)],
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.m05_compare.labels")
    sub = parser.add_subparsers(dest="command", required=True)
    j = sub.add_parser("join")
    j.add_argument("export", type=Path)
    j.add_argument("labels", type=Path)
    j.add_argument("--out", type=Path, required=True)
    g = sub.add_parser("agree")
    g.add_argument("primary", type=Path)
    g.add_argument("second", type=Path)
    g.add_argument("--protocol", action="store_true")
    args = parser.parse_args(argv)
    try:
        if args.command == "join":
            print(f"{join(args.export, args.labels, args.out)} rows written to {args.out}")
        else:
            print(json.dumps(agreement(args.primary, args.second, args.protocol), indent=2))
    except (DatasetError, FileExistsError) as exc:
        print(f"Stopped: {exc}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
