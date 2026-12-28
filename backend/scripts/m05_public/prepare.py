"""Turn the two public datasets into plain JSON for `scripts.m05_public.run`.

    uv run --with pyarrow python -m scripts.m05_public.prepare --scientsbank DIR \\
        --mohler raw-oe.parquet --out DIR

Get the files from Hugging Face (links, revisions and licences are in
`docs/experiments/M05-public-datasets.md`). Each must match the SHA-256 below. pyarrow is used
only here and is not a project dependency. Keep the input and the output out of Git.

Development and test answers go to separate files, and only counts are printed, so nobody sees
a test label by preparing the data.
"""

import argparse
import hashlib
import json
import re
import sys
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any

SHA256 = {
    "train": "b7c65a6b0e3df49b4f7d38a7223ebaea0e17010608309b66af84322da7cb61a7",
    "test-ua": "a3d28086020d40f68ba2b1b543b97463518aea41bf0afbc27f03bcbd4abafe42",
    "test-uq": "0657311e80f0eb61323d1b88ac863605b28ab1aeaf386caf4419a6f48160426a",
    "test-ud": "98c68502cf970d6d5f1c597af80294e3d0bc590caa3d421acae53fb28b57a964",
    "mohler": "6b120a31aac6eb69e5922b954f8dfc27846177394b8d8e6a7590b5741b19cc7c",
}
# SciEntsBank class ids: 0 correct, 1 contradictory, 2 partially correct or incomplete,
# 3 irrelevant, 4 non-domain. Values: 2 expressed, 1 partial, 0 missing or wrong.
SCIENTSBANK_VALUE = {0: 2, 1: 0, 2: 1, 3: 0, 4: 0}
EXAMS = ("E11", "E12")  # marked 0 to 10; every other exercise 0 to 5


def mohler_value(mark: float) -> int:
    """2 for 4 or more out of 5, 1 for 2 up to 4, 0 below 2."""
    return 2 if mark >= 4 else 1 if mark >= 2 else 0


def question_key(answer_id: str) -> str:
    """`EM.45b.110.1` and `E01.Q02.A00` start with the question's own id."""
    return ".".join(answer_id.split(".")[:2])


def same_text(text: str) -> str:
    return re.sub(r"\W+", " ", text.casefold()).strip()


def scientsbank_rows(part: str, rows: Iterable[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for r in rows:
        out.append(
            {
                "id": r["id"],
                "part": part,
                "question": question_key(r["id"]),
                "reference": r["reference_answer"],
                "answer": r["student_answer"],
                "value": SCIENTSBANK_VALUE[r["label"]],
            }
        )
    return _one_reference_per_question(out)


def _one_reference_per_question(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """A question id with two reference answers becomes two questions."""
    seen: dict[str, list[str]] = {}
    for r in rows:
        refs = seen.setdefault(r["question"], [])
        if r["reference"] not in refs:
            refs.append(r["reference"])
        n = refs.index(r["reference"])
        if n:
            r["question"] += f"#{n + 1}"
    return rows


def mohler_rows(
    rows: Iterable[dict[str, Any]],
) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    """Odd exercises are development, even ones test. Test questions whose text is also a
    development question are dropped and returned as the third item."""
    dev, test = [], []
    dev_questions: set[str] = set()
    texts: dict[str, str] = {}
    for r in rows:
        exercise = r["id"].split(".")[0]
        half = 2 if exercise in EXAMS else 1
        is_dev = int(exercise[1:]) % 2 == 1
        key = question_key(r["id"])
        texts[key] = same_text(r["question"])
        if is_dev:
            dev_questions.add(texts[key])
        mark = float(r["score_avg"])
        (dev if is_dev else test).append(
            {
                "id": r["id"],
                "part": "dev" if is_dev else "test",
                "question": key,
                "reference": r["instructor_answer"],
                "answer": r["student_answer"],
                "value": mohler_value(mark),
                "mark": mark,
                "marker1": float(r["score_grader_1"]) / half,
                "marker2": float(r["score_grader_2"]) / half,
            }
        )
    dropped = sorted({r["question"] for r in test if texts[r["question"]] in dev_questions})
    return dev, [r for r in test if r["question"] not in dropped], dropped


def _read(path: Path, name: str) -> list[dict[str, Any]]:
    import pyarrow.parquet as pq

    if hashlib.sha256(path.read_bytes()).hexdigest() != SHA256[name]:
        raise SystemExit(f"{path} is not the expected copy (SHA-256 differs)")
    return pq.read_table(path).to_pylist()


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--scientsbank", type=Path, required=True, help="folder of parquet files")
    parser.add_argument("--mohler", type=Path, required=True, help="raw-oe parquet file")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args(argv)
    args.out.mkdir(parents=True)

    def rows(part: str) -> list[dict[str, Any]]:
        return scientsbank_rows(part, _read(args.scientsbank / f"{part}.parquet", part))

    dev, test, dropped = mohler_rows(_read(args.mohler, "mohler"))
    files = {
        "scientsbank_dev": rows("train"),
        "scientsbank_test": rows("test-uq") + rows("test-ud") + rows("test-ua"),
        "mohler_dev": dev,
        "mohler_test": test,
    }
    for name, items in files.items():
        (args.out / f"{name}.json").write_text(json.dumps(items), encoding="utf-8")
        questions = len({(r["part"], r["question"]) for r in items})
        print(f"{name}: {len(items)} answers, {questions} questions")
    print(f"Mohler test questions dropped because development has the same question: {dropped}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
