"""M08 assistant (API-25) with the real all-MiniLM-L6-v2 model on synthetic notes.

Skipped unless the `semantic` dependency group is installed. Behaviour checks for the outline
points and the advisory "point not found" rule, not an accuracy claim.
"""

import importlib.util

import pytest

from app.ai.errors import ModelUnavailableError
from app.repositories import resource_chunks
from app.schemas.assistant import GuidanceMode, GuidanceRequest
from app.services import assistant, retrieval
from tests.m08_samples import SUBJECT, TOPIC, resource

pytestmark = [
    pytest.mark.semantic,
    pytest.mark.skipif(
        importlib.util.find_spec("sentence_transformers") is None,
        reason="sentence-transformers not installed (uv sync --group semantic)",
    ),
]

LAHORE = (
    "# The Lahore Resolution\n\n"
    "The All-India Muslim League met at Minto Park in Lahore in March 1940. "
    "The Lahore Resolution demanded independent states for the Muslim-majority regions of "
    "British India. A. K. Fazlul Huq moved the resolution."
)
STUDENT = "anonymous-student"


@pytest.fixture(scope="module")
def encoder():
    from app.ai.encoder import MiniLMEncoder

    try:
        return MiniLMEncoder()
    except ModelUnavailableError as exc:
        pytest.skip(str(exc))


@pytest.fixture
def corpus(db, encoder, monkeypatch):
    monkeypatch.setattr(assistant, "get_encoder", lambda: encoder)
    db.drop_collection("resource_chunks")
    resource_chunks.ensure_indexes.cache_clear()
    db.subjects.delete_many({})
    db.topics.delete_many({})
    db.subjects.insert_one({"_id": SUBJECT, "code": "PA", "name": "Pakistan Affairs"})
    db.topics.insert_one({"_id": TOPIC, "subject_id": SUBJECT, "name": "Freedom movement"})
    resource(db, 1, LAHORE, title="Lahore Resolution note")
    retrieval.sync(encoder)


def _ask(mode: GuidanceMode, draft: str | None = None):
    request = GuidanceRequest(
        topic_id=str(TOPIC),
        query="What did the Muslim League demand in 1940?",
        mode=mode,
        draft_text=draft,
    )
    return assistant.guidance(request, STUDENT)


def test_outline_point_is_the_sentence_that_answers_the_question(corpus) -> None:
    result = _ask(GuidanceMode.OUTLINE)
    points = [p for s in result.outline.sections for p in s.points]
    texts = [p.text for p in points]
    assert any(t.startswith("The Lahore Resolution demanded") for t in texts)
    assert not any("#" in t or "\n" in t for t in texts)


def test_paraphrased_point_is_not_flagged(corpus) -> None:
    draft = (
        "In 1940 at Lahore the League asked for separate independent states in the areas "
        "where Muslims were a majority."
    )
    rules = {s.rule_id for s in _ask(GuidanceMode.IMPROVE, draft).suggestions}
    assert "retrieval:point-not-found" not in rules


def test_unrelated_draft_gets_a_link_to_the_point(corpus) -> None:
    draft = "Floods in Sindh destroyed crops and displaced millions of people in 2022."
    suggestions = _ask(GuidanceMode.IMPROVE, draft).suggestions
    missing = [s for s in suggestions if s.rule_id == "retrieval:point-not-found"]
    assert missing
    assert all(m.resource and m.resource.title == "Lahore Resolution note" for m in missing)
