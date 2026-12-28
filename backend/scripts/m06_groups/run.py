"""M06 check: similar past-paper questions and suggested topics, MiniLM against TF-IDF (D43).

    uv run python -m scripts.m06_groups.run --papers papers.json --notes notes.json \\
        --labels ../docs/evidence/M06-groups/topic_labels.csv \\
        --groups ../docs/evidence/M06-groups/groups.csv --out m06_run

Needs `uv sync --group semantic` (MiniLM is loaded directly). No database is used. Choices
(topic profile, grouping threshold) are made on the tuning subject (CA) only; the test subject
(PA) is scored once, at those choices, and the decision rule from the plan
(`docs/experiments/M06-question-groups.md`) is applied to it. The output folder must not exist.
"""

import argparse
import csv
import hashlib
import json
import sys
from collections.abc import Callable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer

from app.ai.encoder import MiniLMEncoder, SentenceEncoder
from app.ai.errors import ModelUnavailableError
from scripts.m06_groups.core import (
    PaperQuestion,
    average_linkage,
    cosine_matrix,
    pair_scores,
    pairs,
    parse_questions,
    read_groups,
    read_topic_labels,
)

TUNE, TEST = "CA", "PA"
METHODS = ("minilm", "tfidf")
PROFILES = ("name", "name+notes")  # simpler first: it wins ties
GRIDS = {
    "minilm": tuple(round(0.30 + 0.05 * i, 2) for i in range(13)),  # 0.30 to 0.90
    "tfidf": tuple(round(0.05 + 0.05 * i, 2) for i in range(16)),  # 0.05 to 0.80
}
TOPIC_GAIN, TOPIC_FLOOR = 0.05, 0.60
GROUP_GAIN, GROUP_PRECISION_FLOOR = 0.05, 0.50
SUBJECTS_FILE = Path(__file__).resolve().parents[3] / "data" / "fixtures" / "subjects.json"
NOTICE = (
    "AGREEMENT WITH AI LABELS. The question summaries and the labels were written by an AI "
    "(Claude); no person has reviewed them. Not accuracy."
)


class DataError(ValueError):
    pass


def require(ok: bool, message: str) -> None:
    if not ok:
        raise DataError(message)


Vectorise = Callable[[list[str], list[str]], tuple[np.ndarray, np.ndarray]]


def minilm_vectors(encoder: SentenceEncoder) -> Vectorise:
    def run(questions: list[str], profiles: list[str]) -> tuple[np.ndarray, np.ndarray]:
        vectors = encoder.encode(questions + profiles)
        return vectors[: len(questions)], vectors[len(questions) :]

    return run


def tfidf_vectors(questions: list[str], profiles: list[str]) -> tuple[np.ndarray, np.ndarray]:
    model = TfidfVectorizer(
        lowercase=True, stop_words="english", ngram_range=(1, 2), sublinear_tf=True
    )
    matrix = model.fit_transform(questions + profiles).toarray()
    return matrix[: len(questions)], matrix[len(questions) :]


def load(args: argparse.Namespace) -> tuple[dict[str, list[PaperQuestion]], dict[str, Any]]:
    papers = json.loads(args.papers.read_text(encoding="utf-8"))["resources"]
    questions: dict[str, list[PaperQuestion]] = {}
    for paper in papers:
        require(paper.get("type", "PAPER") == "PAPER", f"{paper.get('key')}: not a paper")
        for q in parse_questions(paper):
            questions.setdefault(q.subject, []).append(q)
    ids = [q.question_id for qs in questions.values() for q in qs]
    require(len(ids) == len(set(ids)), "two questions share a subject, year and number")
    require({TUNE, TEST} <= set(questions), f"need questions for {TUNE} and {TEST}")
    subjects = json.loads(SUBJECTS_FILE.read_text(encoding="utf-8"))["subjects"]
    topics = {
        s["code"]: [(t["code"], t["name"]) for t in s["topics"]]
        for s in subjects
        if s["code"] in questions
    }
    notes = json.loads(args.notes.read_text(encoding="utf-8"))["resources"]
    titles: dict[str, list[str]] = {}
    for note in notes:
        for topic in note.get("topics") or ():
            titles.setdefault(topic, []).append(str(note["title"]))
    labels = read_topic_labels(args.labels)
    require(set(labels) == set(ids), "topic labels must cover every question exactly once")
    for qs in questions.values():
        for q in qs:
            allowed = {code for code, _ in topics[q.subject]}
            require(set(labels[q.question_id]) <= allowed, f"{q.question_id}: label not in subject")
    groups = read_groups(args.groups)
    seen: set[str] = set()
    for gid, members in groups.items():
        require(len(members) >= 2, f"{gid}: a group needs two questions")
        require(set(members) <= set(ids), f"{gid}: unknown question")
        require(not set(members) & seen, f"{gid}: a question is in two groups")
        require(len({m.split("-")[0] for m in members}) == 1, f"{gid}: mixes subjects")
        seen |= set(members)
    return questions, {"topics": topics, "titles": titles, "labels": labels, "groups": groups}


def profile_texts(
    topics: Sequence[tuple[str, str]], titles: dict[str, list[str]], kind: str
) -> list[str]:
    if kind == "name":
        return [name for _, name in topics]
    return [". ".join([name, *sorted(titles.get(code, []))]) for code, name in topics]


def suggest_topics(
    qs: Sequence[PaperQuestion], ctx: dict[str, Any], vectorise: Vectorise, kind: str
) -> list[dict[str, Any]]:
    topics = ctx["topics"][qs[0].subject]
    qv, pv = vectorise([q.text for q in qs], profile_texts(topics, ctx["titles"], kind))
    sims = cosine_matrix(qv, pv)
    rows = []
    for q, row in zip(qs, sims, strict=True):
        best = int(np.argmax(row))  # first topic on an exact tie
        code = topics[best][0]
        labels = ctx["labels"][q.question_id]
        rows.append(
            {
                "question_id": q.question_id,
                "suggested": code,
                "similarity": round(float(row[best]), 4),
                "agrees": int(code in labels),
                "strict": int(code == labels[0]),
                "in_paper_tags": int(code in q.paper_topics),
            }
        )
    return rows


def topic_summary(rows: Sequence[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    return {
        "n": n,
        "agreement": round(sum(r["agrees"] for r in rows) / n, 4),
        "strict": round(sum(r["strict"] for r in rows) / n, 4),
        "in_paper_tags": round(sum(r["in_paper_tags"] for r in rows) / n, 4),
    }


def gold_pairs(qs: Sequence[PaperQuestion], ctx: dict[str, Any]) -> set[frozenset[str]]:
    subject_groups = [g for g in ctx["groups"].values() if g[0].startswith(qs[0].subject + "-")]
    return pairs(subject_groups)


def group(
    qs: Sequence[PaperQuestion], ctx: dict[str, Any], vectorise: Vectorise, kind: str, t: float
) -> list[list[str]]:
    topics = ctx["topics"][qs[0].subject]
    qv, _ = vectorise([q.text for q in qs], profile_texts(topics, ctx["titles"], kind))
    clusters = average_linkage(cosine_matrix(qv, qv), t)
    return [[qs[i].question_id for i in c] for c in clusters]


def evaluate(
    questions: dict[str, list[PaperQuestion]], ctx: dict[str, Any], encoder: SentenceEncoder
) -> dict[str, Any]:
    vectorisers = {"minilm": minilm_vectors(encoder), "tfidf": tfidf_vectors}
    tune, test = questions[TUNE], questions[TEST]
    out: dict[str, Any] = {"tuning": {}, "test": {}, "topic_detail": [], "group_detail": []}
    for method in METHODS:
        vec = vectorisers[method]
        # Topic profile, chosen on the tuning subject.
        by_kind = {kind: topic_summary(suggest_topics(tune, ctx, vec, kind)) for kind in PROFILES}
        kind = max(PROFILES, key=lambda k: (by_kind[k]["agreement"], -PROFILES.index(k)))
        # Grouping threshold, chosen on the tuning subject.
        gold = gold_pairs(tune, ctx)
        grid = []
        for t in GRIDS[method]:
            scores = pair_scores(pairs(group(tune, ctx, vec, kind, t)), gold)
            grid.append({"threshold": t, **scores})
        best = max(grid, key=lambda r: (r["f1"], r["precision"], r["threshold"]))
        out["tuning"][method] = {
            "profiles": by_kind,
            "profile": kind,
            "grid": grid,
            "threshold": best["threshold"],
        }
        # The test subject, once, at those choices.
        topic_rows = suggest_topics(test, ctx, vec, kind)
        clusters = group(test, ctx, vec, kind, best["threshold"])
        out["test"][method] = {
            "topics": topic_summary(topic_rows),
            "groups": pair_scores(pairs(clusters), gold_pairs(test, ctx)),
            "clusters_of_two_or_more": sum(len(c) > 1 for c in clusters),
        }
        out["topic_detail"] += [{"method": method, **r} for r in topic_rows]
        out["group_detail"] += [
            {"method": method, "cluster": i, "question_ids": ";".join(c)}
            for i, c in enumerate(clusters, 1)
            if len(c) > 1
        ]
    out["verdict"] = verdict(out["test"])
    return out


def verdict(test: dict[str, Any]) -> dict[str, Any]:
    ai, base = test["minilm"], test["tfidf"]
    topic_gain = round(ai["topics"]["agreement"] - base["topics"]["agreement"], 4)
    group_gain = round(ai["groups"]["f1"] - base["groups"]["f1"], 4)
    return {
        "topic_gain": topic_gain,
        "topics_enter_app": topic_gain >= TOPIC_GAIN and ai["topics"]["agreement"] >= TOPIC_FLOOR,
        "group_gain": group_gain,
        "groups_enter_app": group_gain >= GROUP_GAIN
        and ai["groups"]["precision"] >= GROUP_PRECISION_FLOOR,
    }


def _sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write_csv(path: Path, rows: Sequence[dict[str, Any]]) -> None:
    with path.open("x", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None, encoder: SentenceEncoder | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m scripts.m06_groups.run")
    for name in ("--papers", "--notes", "--labels", "--groups", "--out"):
        parser.add_argument(name, type=Path, required=True)
    args = parser.parse_args(argv)
    try:
        if args.out.exists():
            raise DataError(f"{args.out} exists; nothing is overwritten")
        questions, ctx = load(args)
        encoder = encoder or MiniLMEncoder()
    except (DataError, ModelUnavailableError) as exc:
        print(f"Not run: {exc}", file=sys.stderr)
        return 2
    result = evaluate(questions, ctx, encoder)
    args.out.mkdir(parents=True)
    _write_csv(args.out / "topic_detail.csv", result.pop("topic_detail"))
    _write_csv(args.out / "group_detail.csv", result.pop("group_detail"))
    manifest = {
        "notice": NOTICE,
        "created_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "tuning_subject": TUNE,
        "test_subject": TEST,
        "counts": {s: len(qs) for s, qs in sorted(questions.items())},
        "inputs": {
            name: {"file": getattr(args, name).name, "sha256": _sha256(getattr(args, name))}
            for name in ("papers", "notes", "labels", "groups")
        },
        "rule": {
            "topic_gain": TOPIC_GAIN,
            "topic_floor": TOPIC_FLOOR,
            "group_gain": GROUP_GAIN,
            "group_precision_floor": GROUP_PRECISION_FLOOR,
        },
        "encoder_model_id": getattr(encoder, "model_id", type(encoder).__name__),
        **result,
    }
    with (args.out / "manifest.json").open("x", encoding="utf-8") as handle:
        json.dump(manifest, handle, indent=2)
        handle.write("\n")
    print(NOTICE)
    for method in METHODS:
        tuned, tested = result["tuning"][method], result["test"][method]
        print(
            f"{method:<7} profile={tuned['profile']:<10} t={tuned['threshold']:<5} "
            f"PA topics={tested['topics']} PA groups={tested['groups']}"
        )
    print(f"Verdict: {result['verdict']}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
