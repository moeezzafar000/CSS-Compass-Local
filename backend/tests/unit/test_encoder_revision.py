"""The MiniLM encoder loads one frozen revision of the model (D61), not the latest upload."""

import re
import sys
import types

import pytest

from app.ai import encoder


def test_the_revision_is_a_full_commit_hash() -> None:
    assert re.fullmatch(r"[0-9a-f]{40}", encoder.MODEL_REVISION)


def test_the_model_is_loaded_at_the_pinned_revision(monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[tuple[object, ...], dict[str, object]]] = []

    class FakeSentenceTransformer:
        max_seq_length = 256

        def __init__(self, *args: object, **kwargs: object) -> None:
            calls.append((args, kwargs))

    fake = types.ModuleType("sentence_transformers")
    fake.SentenceTransformer = FakeSentenceTransformer  # type: ignore[attr-defined]
    monkeypatch.setitem(sys.modules, "sentence_transformers", fake)

    loaded = encoder.MiniLMEncoder()

    assert loaded.model_id == encoder.MODEL_ID
    assert calls == [((encoder.MODEL_ID,), {"revision": encoder.MODEL_REVISION, "device": "cpu"})]
