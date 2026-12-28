"""M08 search with the real all-MiniLM-L6-v2 model on synthetic notes.

Skipped unless the `semantic` dependency group is installed (`uv sync --group semantic`)
and the model loads. CI does not install it. These are behaviour checks for the starting
threshold (0.45), not a Recall@5 claim: that needs the 40 labelled retrieval queries.
"""

import importlib.util

import pytest

from app.ai.errors import ModelUnavailableError
from app.repositories import resource_chunks
from app.services import retrieval
from app.services.retrieval import RetrievalStatus
from tests.m08_samples import resource

pytestmark = [
    pytest.mark.semantic,
    pytest.mark.skipif(
        importlib.util.find_spec("sentence_transformers") is None,
        reason="sentence-transformers not installed (uv sync --group semantic)",
    ),
]

NOTES = {
    1: "The Lahore Resolution was passed by the All-India Muslim League on 23 March 1940. "
    "It demanded independent states for the Muslim-majority regions of British India.",
    2: "Pakistan is among the countries most exposed to climate change. Melting glaciers "
    "and the 2022 floods displaced millions and damaged crops across Sindh.",
    3: "Photosynthesis lets green plants turn sunlight, water and carbon dioxide into "
    "glucose and oxygen inside their chloroplasts.",
}


@pytest.fixture(scope="module")
def encoder():
    from app.ai.encoder import MiniLMEncoder

    try:
        return MiniLMEncoder()
    except ModelUnavailableError as exc:
        pytest.skip(str(exc))


@pytest.fixture
def corpus(db, encoder):
    db.drop_collection("resource_chunks")
    resource_chunks.ensure_indexes.cache_clear()
    for n, body in NOTES.items():
        resource(db, n, body)
    retrieval.sync(encoder)
    return db


@pytest.mark.parametrize(
    ("query", "expected"),
    [
        ("What did the Muslim League demand in 1940?", 1),
        ("How did floods and glaciers affect Pakistan?", 2),
        ("How do plants make food from sunlight?", 3),
    ],
)
def test_paraphrased_query_finds_the_right_note_first(corpus, encoder, query, expected) -> None:
    result = retrieval.search(query, encoder=encoder)
    assert result.status is RetrievalStatus.OK
    assert result.hits[0].resource_id == f"{expected:024x}"


def test_off_corpus_query_abstains(corpus, encoder) -> None:
    result = retrieval.search("Rules of cricket bowling actions", encoder=encoder)
    assert result.status is RetrievalStatus.INSUFFICIENT_EVIDENCE
