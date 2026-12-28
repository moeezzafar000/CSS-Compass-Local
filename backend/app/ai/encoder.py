"""M05 sentence encoder: frozen `all-MiniLM-L6-v2` on CPU (SRS 6.8), behind a small protocol.

The model is optional. It loads only when `SEMANTIC_MODEL_ENABLED=true` and the `semantic`
dependency group is installed (`uv sync --group semantic`). Otherwise `get_encoder()` raises
`ModelUnavailableError`, which callers turn into "feedback unavailable" (503 or a
not-scored status), never a score.

Vectors are L2-normalized, so a dot product is the cosine similarity.
"""

from collections import OrderedDict
from functools import lru_cache
from typing import Protocol

import numpy as np

from app.ai.errors import ModelUnavailableError
from app.config import get_settings

MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
# The exact files the evidence and the news classifier were made with (SRS 6.8 "frozen", NFR-11). A
# later upload to the model's main branch is never picked up; change this only on purpose (D61).
MODEL_REVISION = "1110a243fdf4706b3f48f1d95db1a4f5529b4d41"


class SentenceEncoder(Protocol):
    model_id: str
    max_tokens: int  # the model's input limit, special tokens included

    def count_tokens(self, text: str) -> int:
        """Tokenizer tokens in `text`, not counting the special tokens."""
        ...

    def encode(self, texts: list[str]) -> np.ndarray:
        """One L2-normalized row per text."""
        ...


class MiniLMEncoder:
    SPECIAL_TOKENS = 2  # [CLS] and [SEP]

    def __init__(self) -> None:
        try:
            from sentence_transformers import SentenceTransformer
        except ImportError as exc:
            raise ModelUnavailableError(
                "sentence-transformers is not installed (uv sync --group semantic)"
            ) from exc
        try:
            self._model = SentenceTransformer(MODEL_ID, revision=MODEL_REVISION, device="cpu")
        except Exception as exc:  # download/cache failures come in many types
            raise ModelUnavailableError(f"could not load {MODEL_ID}: {exc}") from exc
        self.model_id = MODEL_ID
        self.max_tokens = int(self._model.max_seq_length)

    def count_tokens(self, text: str) -> int:
        return len(self._model.tokenizer.tokenize(text))

    def encode(self, texts: list[str]) -> np.ndarray:
        for text in texts:  # SRS 4.9: verify every input fits, special tokens included
            if self.count_tokens(text) + self.SPECIAL_TOKENS > self.max_tokens:
                raise ValueError("encoder input is longer than the model limit")
        vectors = self._model.encode(
            texts, normalize_embeddings=True, convert_to_numpy=True, show_progress_bar=False
        )
        return np.asarray(vectors, dtype=np.float32)


@lru_cache(maxsize=1)
def _load() -> MiniLMEncoder:
    return MiniLMEncoder()


def get_encoder() -> SentenceEncoder:
    """The shared encoder. Raises `ModelUnavailableError` when disabled or missing."""
    if not get_settings().semantic_model_enabled:
        raise ModelUnavailableError("SEMANTIC_MODEL_ENABLED is off")
    return _load()


class ConceptVectorCache:
    """Concept/alias vectors keyed by `(model_id, concepts_hash)` (docs/modules/M05.md).

    A published rubric version never changes, so its vectors never go stale. Small LRU so a
    long-running worker does not grow without bound.
    """

    def __init__(self, max_entries: int = 128) -> None:
        self._max = max_entries
        self._items: OrderedDict[tuple[str, str], np.ndarray] = OrderedDict()

    def get_or_encode(
        self, encoder: SentenceEncoder, concepts_hash: str, texts: list[str]
    ) -> np.ndarray:
        key = (encoder.model_id, concepts_hash)
        if key in self._items:
            self._items.move_to_end(key)
            return self._items[key]
        vectors = encoder.encode(texts)
        self._items[key] = vectors
        if len(self._items) > self._max:
            self._items.popitem(last=False)
        return vectors

    def clear(self) -> None:
        self._items.clear()


concept_vectors = ConceptVectorCache()
