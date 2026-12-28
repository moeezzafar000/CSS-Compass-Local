"""M07 news classifier: logistic regression on frozen MiniLM vectors (decision D39).

`scripts/m07_classifier` trains it on public labelled news and saves plain arrays, so the app
needs numpy only. It answers a category or NOT_RELEVANT, with a confidence. The first one could
not answer PAKISTAN, because its training data had no such label (`knows_pakistan`). What the
answer means for an item is decided in `services/news_sorting.py`.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np

from app.ai.encoder import SentenceEncoder, get_encoder
from app.ai.errors import ModelUnavailableError
from app.config import get_settings

NOT_RELEVANT = "NOT_RELEVANT"
SPECIAL_TOKENS = 2  # [CLS] and [SEP]


@dataclass(frozen=True)
class Prediction:
    label: str  # a category code or NOT_RELEVANT
    confidence: float


class NewsClassifier:
    def __init__(self, path: Path, encoder: SentenceEncoder) -> None:
        try:
            with np.load(path, allow_pickle=False) as saved:
                kind = str(saved["kind"])
                self.version = str(saved["version"])
                self.limit = float(saved["limit"])
                self._labels = [str(label) for label in saved["labels"]]
                self._coef = saved["coef"]
                self._intercept = saved["intercept"]
        except (OSError, ValueError, KeyError) as exc:
            raise ModelUnavailableError(f"could not read the news classifier: {exc}") from exc
        if kind != "minilm" or len(self._labels) != len(self._coef):
            raise ModelUnavailableError("the news classifier file is not one this app can use")
        self.knows_pakistan = "PAKISTAN" in self._labels
        self._encoder = encoder

    def predict(self, texts: Sequence[str]) -> list[Prediction | None]:
        """One answer per text, in one batch. None when a text is too long for the encoder."""
        room = self._encoder.max_tokens - SPECIAL_TOKENS
        fits = [i for i, text in enumerate(texts) if self._encoder.count_tokens(text) <= room]
        out: list[Prediction | None] = [None] * len(texts)
        if not fits:
            return out
        scores = self._encoder.encode([texts[i] for i in fits]) @ self._coef.T + self._intercept
        chances = np.exp(scores - scores.max(axis=1, keepdims=True))
        chances /= chances.sum(axis=1, keepdims=True)
        for i, row in zip(fits, chances, strict=True):
            best = int(row.argmax())
            out[i] = Prediction(self._labels[best], float(row[best]))
        return out


@lru_cache(maxsize=1)
def _load(path: Path) -> NewsClassifier:
    return NewsClassifier(path, get_encoder())


def get_classifier() -> NewsClassifier:
    """The shared classifier. Raises `ModelUnavailableError` when it is off or missing."""
    settings = get_settings()
    if not settings.news_classifier_enabled:
        raise ModelUnavailableError("NEWS_CLASSIFIER_ENABLED is off")
    return _load(settings.news_classifier_path)
