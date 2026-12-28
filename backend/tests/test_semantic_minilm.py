"""M05 with the real all-MiniLM-L6-v2 model on the seeded rubrics and adversarial answers.

Skipped unless the `semantic` dependency group is installed (`uv sync --group semantic`)
and the model loads (it downloads once into the Hugging Face cache). CI does not install it.
Expectations are loose behaviour checks for the provisional thresholds, not accuracy claims.
"""

import importlib.util

import pytest

from app.ai.errors import ModelUnavailableError
from app.services.semantic_evaluation import ConceptStatus, EvaluationStatus, evaluate_answer
from tests.m05_samples import answer_cases, fixture_rubric

pytestmark = [
    pytest.mark.semantic,
    pytest.mark.skipif(
        importlib.util.find_spec("sentence_transformers") is None,
        reason="sentence-transformers not installed (uv sync --group semantic)",
    ),
]


@pytest.fixture(scope="module")
def encoder():
    from app.ai.encoder import MiniLMEncoder

    try:
        return MiniLMEncoder()
    except ModelUnavailableError as exc:
        pytest.skip(str(exc))


@pytest.mark.parametrize("case", answer_cases(), ids=lambda c: c["key"])
def test_answer_case(case, encoder) -> None:
    body = fixture_rubric(case["rubric"])
    result = evaluate_answer(case["answer"], body, body["subject"], encoder=encoder)
    expect = case["expect"]
    by_id = {c.concept_id: c.status for c in result.concepts}
    assert result.mark is None and result.coverage_index is None  # gate not passed
    if "status" in expect:
        assert result.status.value == expect["status"]
    for code in expect.get("reasons", []):
        assert code in {r.code for r in result.reasons}
    for concept_id in expect.get("not_detected_or_uncertain", []):
        assert by_id[concept_id] is not ConceptStatus.DETECTED, concept_id
    if "detected_any" in expect:
        assert any(by_id[c] is ConceptStatus.DETECTED for c in expect["detected_any"])


@pytest.mark.parametrize(
    "key", ["PA-DESC-1", "PA-DESC-2", "PA-DESC-3", "CA-DESC-1", "CA-DESC-2", "CA-DESC-3"]
)
def test_model_answers_have_evidence_for_every_concept(key, encoder) -> None:
    body = fixture_rubric(key)
    result = evaluate_answer(body["model_answer"], body, body["subject"], encoder=encoder)
    assert result.status in (EvaluationStatus.EVALUATED, EvaluationStatus.ABSTAINED)
    assert result.detected >= 1
    assert result.versions.model_id == "sentence-transformers/all-MiniLM-L6-v2"
    for concept in result.concepts:
        evidence = concept.evidence
        assert body["model_answer"][evidence.start : evidence.end] == evidence.text


def test_long_answer_is_windowed_and_every_window_fits(encoder) -> None:
    body = fixture_rubric("CA-DESC-3")
    others = [fixture_rubric(k)["model_answer"] for k in ("CA-DESC-1", "CA-DESC-2", "PA-DESC-3")]
    answer = " ".join([*others, body["model_answer"]])  # the relevant part comes last
    assert encoder.count_tokens(answer) > 180
    result = evaluate_answer(answer, body, "CA", encoder=encoder)
    assert result.status is not EvaluationStatus.UNSUPPORTED_INPUT
    # FR-025: text after the first window is still matched.
    assert any(c.evidence.start >= answer.index(body["model_answer"]) for c in result.concepts)


@pytest.mark.parametrize(
    ("key", "concept_id", "answer"),
    [
        (
            "PA-DESC-1",
            "c2",
            "The Lahore Resolution was presented by the Congress party at Lahore in 1940.",
        ),
        (
            "PA-DESC-1",
            "c2",
            "The Lahore Resolution was passed in 1930 at the Muslim League session in Lahore.",
        ),
        (
            "CA-DESC-1",
            "c1",
            "A global slowdown increases the demand for exports of textiles from Pakistan.",
        ),
    ],
)
def test_a_listed_wrong_fact_is_not_shown_as_detected(key, concept_id, answer, encoder) -> None:
    body = fixture_rubric(key)
    result = evaluate_answer(answer, body, body["subject"], encoder=encoder)
    concept = next(c for c in result.concepts if c.concept_id == concept_id)
    assert concept.status is ConceptStatus.UNCERTAIN
    assert any(rule.startswith(f"{concept_id}-wrong-") for rule in concept.caution_rule_ids)
