"""M05 fact checker: does a student's sentence contradict an expected point?

A ready-made natural language inference model, used as published (Apache-2.0, pinned revision) on
CPU. It reads two texts and gives three probabilities that add up to 1. It compares sentences and
knows no facts of its own, so the expected point must be a full statement.

The test behind it is `docs/experiments/M05-fact-check.md`.
"""

from collections.abc import Sequence
from typing import Protocol

import numpy as np

from app.ai.errors import ModelUnavailableError

MODEL_ID = "cross-encoder/nli-deberta-v3-small"
REVISION = "fa2804872c3b4bd748f38c0185cc85775361e735"
CONTRADICTS, AGREES, NEUTRAL = 0, 1, 2  # columns of `check`
LABELS = ("contradiction", "entailment", "neutral")


class FactChecker(Protocol):
    model_id: str

    def check(self, pairs: Sequence[tuple[str, str]]) -> np.ndarray:
        """One row per (student sentence, expected point): contradicts, agrees, neutral."""
        ...


class NliFactChecker:
    def __init__(self) -> None:
        try:
            from sentence_transformers import CrossEncoder
        except ImportError as exc:
            raise ModelUnavailableError(
                "sentence-transformers is not installed (uv sync --group semantic)"
            ) from exc
        try:
            self._model = CrossEncoder(MODEL_ID, revision=REVISION, device="cpu", max_length=512)
        except Exception as exc:  # download/cache failures come in many types
            raise ModelUnavailableError(f"could not load {MODEL_ID}: {exc}") from exc
        labels = self._model.model.config.id2label
        if tuple(labels[i] for i in range(3)) != LABELS:
            raise ModelUnavailableError(f"{MODEL_ID} has unexpected labels: {labels}")
        self.model_id = f"{MODEL_ID}@{REVISION[:8]}"

    def check(self, pairs: Sequence[tuple[str, str]]) -> np.ndarray:
        if not pairs:
            return np.empty((0, 3), dtype=np.float32)
        scores = self._model.predict(
            list(pairs), apply_softmax=True, convert_to_numpy=True, show_progress_bar=False
        )
        return np.asarray(scores, dtype=np.float32)
