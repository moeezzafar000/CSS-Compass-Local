"""Pieces shared by the M06 grouping check: reading past-paper questions, topic profiles,
average-linkage grouping and the measures (D43)."""

import csv
import re
from collections.abc import Sequence
from dataclasses import dataclass
from itertools import combinations
from pathlib import Path

import numpy as np

QUESTION_LINE = re.compile(r"^\s*[-*]\s*\*\*Question (\d+)\*\*\s*\((\d+) marks\):\s*(.+?)\s*$")


@dataclass(frozen=True)
class PaperQuestion:
    question_id: str  # SUBJECT-YEAR-Qn
    subject: str
    year: int
    number: int
    text: str
    paper_topics: tuple[str, ...]


def parse_questions(paper: dict) -> list[PaperQuestion]:
    """The "**Question N** (M marks): text" lines of one PAPER resource body."""
    found = []
    for line in str(paper.get("body_markdown") or "").splitlines():
        match = QUESTION_LINE.match(line)
        if match:
            number = int(match.group(1))
            found.append(
                PaperQuestion(
                    question_id=f"{paper['subject']}-{paper['year']}-Q{number}",
                    subject=str(paper["subject"]),
                    year=int(paper["year"]),
                    number=number,
                    text=match.group(3),
                    paper_topics=tuple(paper.get("topics") or ()),
                )
            )
    return found


def cosine_matrix(a: np.ndarray, b: np.ndarray) -> np.ndarray:
    def unit(m: np.ndarray) -> np.ndarray:
        norms = np.linalg.norm(m, axis=1, keepdims=True)
        return m / np.where(norms == 0, 1.0, norms)

    return unit(np.asarray(a, dtype=np.float64)) @ unit(np.asarray(b, dtype=np.float64)).T


def average_linkage(similarity: np.ndarray, threshold: float) -> list[list[int]]:
    """Merge the two groups with the highest average pairwise similarity while it is at least
    `threshold`. Ties go to the pair with the smallest indices, so the result is repeatable."""
    groups: list[list[int]] = [[i] for i in range(similarity.shape[0])]
    while len(groups) > 1:
        best, pair = -np.inf, None
        for x, y in combinations(range(len(groups)), 2):
            value = float(similarity[np.ix_(groups[x], groups[y])].mean())
            if value > best + 1e-12:
                best, pair = value, (x, y)
        if pair is None or best < threshold:
            break
        x, y = pair
        groups[x] = sorted(groups[x] + groups[y])
        del groups[y]
    return sorted(groups, key=lambda g: g[0])


def pairs(groups: Sequence[Sequence[str]]) -> set[frozenset[str]]:
    return {frozenset(p) for g in groups for p in combinations(sorted(g), 2)}


def pair_scores(predicted: set[frozenset[str]], gold: set[frozenset[str]]) -> dict[str, float]:
    tp = len(predicted & gold)
    precision = tp / len(predicted) if predicted else 0.0
    recall = tp / len(gold) if gold else 0.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round(f1, 4),
        "predicted_pairs": len(predicted),
        "gold_pairs": len(gold),
        "true_pairs": tp,
    }


def read_topic_labels(path: Path) -> dict[str, tuple[str, ...]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {r["question_id"]: tuple(r["topics"].split(";")) for r in csv.DictReader(handle)}


def read_groups(path: Path) -> dict[str, tuple[str, ...]]:
    with path.open(encoding="utf-8", newline="") as handle:
        return {r["group_id"]: tuple(r["question_ids"].split(";")) for r in csv.DictReader(handle)}
