"""Synthetic rubrics, answer cases and a scripted encoder for the M05 evaluation tests."""

import copy
import json
import math
from pathlib import Path

import numpy as np

from scripts.seed_build import concept_resource_ids

FIXTURES = Path(__file__).resolve().parents[2] / "data" / "fixtures"


def fixture_rubric(key: str) -> dict:
    """A rubric from data/fixtures/rubrics.json, shaped like a stored rubric version."""
    rubrics = json.loads((FIXTURES / "rubrics.json").read_text(encoding="utf-8"))["rubrics"]
    rubric = copy.deepcopy(next(r for r in rubrics if r["key"] == key))
    rubric["concepts"] = [concept_resource_ids(c) for c in rubric.get("concepts") or []]
    rubric["rubric_id"] = key
    rubric["version"] = 1
    return rubric


def answer_cases() -> list[dict]:
    path = FIXTURES / "m05_answer_cases.json"
    return json.loads(path.read_text(encoding="utf-8"))["cases"]


def rubric(concepts: int = 4, **overrides) -> dict:
    """A small DESCRIPTIVE rubric. Concept k looks for "topic k"."""
    body = {
        "rubric_id": "R1",
        "version": 2,
        "question_type": "DESCRIPTIVE",
        "model_answer": "Synthetic model answer.",
        "concepts": [
            {
                "id": f"c{k}",
                "description": f"Expected point {k}",
                "aliases": [f"topic {k}"],
                "weight": 1,
            }
            for k in range(1, concepts + 1)
        ],
    }
    body.update(overrides)
    return body


class ScriptedEncoder:
    """Gives exact, chosen cosines so the evaluator's rules can be tested without a model.

    Every description/alias of concept k encodes to the unit vector e_k. An answer text that
    contains a scripted sentence gets that sentence's score on e_k (x0.9 when the text is a
    longer window around it), so cosine(alias k, text) is exactly the scripted score.
    Tokens are whitespace words.
    """

    model_id = "test/scripted"

    def __init__(self, rubric_body: dict, scores: dict[str, dict[str, float]], max_tokens=256):
        self.max_tokens = max_tokens
        self.calls: list[list[str]] = []
        self._ids = [c["id"] for c in rubric_body["concepts"]]
        self._targets = {}
        for k, concept in enumerate(rubric_body["concepts"], start=1):
            for text in [concept["description"], *concept["aliases"]]:
                self._targets[text] = k
        self._scores = scores

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def encode(self, texts: list[str]) -> np.ndarray:
        self.calls.append(list(texts))
        rows = np.zeros((len(texts), len(self._ids) + 1), dtype=np.float32)
        for i, text in enumerate(texts):
            if text in self._targets:
                rows[i, self._targets[text]] = 1.0
                continue
            for sentence, by_concept in self._scores.items():
                if sentence in text:
                    factor = 1.0 if text == sentence else 0.9
                    for concept_id, score in by_concept.items():
                        k = self._ids.index(concept_id) + 1
                        rows[i, k] = max(rows[i, k], score * factor)
            rest = 1.0 - float(np.sum(rows[i] ** 2))
            rows[i, 0] = math.sqrt(max(rest, 0.0))
            rows[i] /= np.linalg.norm(rows[i])
        return rows
