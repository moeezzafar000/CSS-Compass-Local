"""Synthetic resources and a model-free encoder for the M08 retrieval tests."""

import re
import zlib

import numpy as np
from bson import ObjectId

DIM = 512


class BagOfWordsEncoder:
    """Hashed bag of lowercase words, L2-normalized: same words -> cosine 1, none -> 0.

    Tokens are whitespace words, like the M05 ScriptedEncoder.
    """

    def __init__(self, model_id: str = "test/bag-of-words", max_tokens: int = 256) -> None:
        self.model_id = model_id
        self.max_tokens = max_tokens
        self.calls: list[list[str]] = []

    def count_tokens(self, text: str) -> int:
        return len(text.split())

    def encode(self, texts: list[str]) -> np.ndarray:
        self.calls.append(list(texts))
        rows = np.zeros((len(texts), DIM), dtype=np.float32)
        for i, text in enumerate(texts):
            assert self.count_tokens(text) + 2 <= self.max_tokens, "over the model limit"
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                rows[i, zlib.crc32(word.encode()) % DIM] += 1.0
            norm = np.linalg.norm(rows[i])
            if norm:
                rows[i] /= norm
        return rows


SUBJECT = ObjectId("a" * 24)
OTHER_SUBJECT = ObjectId("b" * 24)
TOPIC = ObjectId("c" * 24)
OTHER_TOPIC = ObjectId("d" * 24)


def resource(db, n: int, body: str | None, **overrides) -> ObjectId:
    resource_id = ObjectId(f"{n:024x}")
    db.resources.insert_one(
        {
            "_id": resource_id,
            "type": "NOTE",
            "title": f"Synthetic resource {n}",
            "subject_id": SUBJECT,
            "topic_ids": [TOPIC],
            "source_id": ObjectId("e" * 24),
            "body_markdown": body,
            "status": "PUBLISHED",
            "revision": 1,
            **overrides,
        }
    )
    return resource_id
