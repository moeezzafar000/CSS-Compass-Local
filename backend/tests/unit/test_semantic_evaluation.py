"""M05 evaluation core with a scripted encoder: statuses, cautions, gaps, abstention, gate.

The real MiniLM model is exercised in tests/test_semantic_minilm.py (skipped when absent).
"""

import pytest

from app.ai.encoder import ConceptVectorCache, concept_vectors
from app.ai.errors import ModelUnavailableError
from app.services.semantic_evaluation import (
    NEGATION_RULE_ID,
    ConceptStatus,
    EvaluationStatus,
    EvaluatorConfig,
    IndexStatus,
    concept_status,
    evaluate_answer,
)
from tests.m05_samples import ScriptedEncoder, answer_cases, fixture_rubric, rubric

GATE_ON = EvaluatorConfig(index_gate_passed=True)

# Four ordinary sentences, one per concept, long enough to pass the short-answer note.
S1 = "The first part of the answer explains the opening idea in some detail here."
S2 = "The second part of the answer describes the next development with an example."
S3 = "The third part of the answer discusses a consequence that followed it later."
S4 = "The fourth part of the answer concludes by linking the ideas to the present."
ANSWER = " ".join([S1, S2, S3, S4])


@pytest.fixture(autouse=True)
def _fresh_vector_cache() -> None:
    concept_vectors.clear()


def run(scores: dict[str, dict[str, float]], body=None, answer=ANSWER, config=None, code="PA"):
    body = body or rubric()
    encoder = ScriptedEncoder(body, scores)
    result = evaluate_answer(answer, body, code, encoder=encoder, config=config or GATE_ON)
    return result, encoder


def statuses(result) -> dict[str, str]:
    return {c.concept_id: c.status.value for c in result.concepts}


# --- UT-06: threshold boundaries -------------------------------------------------------


@pytest.mark.parametrize(
    ("score", "expected"),
    [
        (0.35 - 1e-6, ConceptStatus.NOT_DETECTED),
        (0.35, ConceptStatus.UNCERTAIN),
        (0.60 - 1e-6, ConceptStatus.UNCERTAIN),
        (0.60, ConceptStatus.DETECTED),
        (0.99, ConceptStatus.DETECTED),
    ],
)
def test_threshold_boundaries(score, expected) -> None:
    assert concept_status(score, False, EvaluatorConfig()) is expected


def test_a_caution_always_gives_uncertain() -> None:
    assert concept_status(0.95, True, EvaluatorConfig()) is ConceptStatus.UNCERTAIN
    assert concept_status(0.10, True, EvaluatorConfig()) is ConceptStatus.UNCERTAIN


def test_thresholds_must_be_ordered() -> None:
    with pytest.raises(ValueError):
        EvaluatorConfig(t_low=0.7, t_high=0.6)


# --- Statuses, evidence and the index --------------------------------------------------


def test_srs_appendix_example_two_detected_one_uncertain_gives_50() -> None:
    """SRS Appendix I: C1, C2 detected, C3 uncertain, C4 not detected. 25% uncertain does
    not exceed the abstention rule, so with the gate passed the index is 50.0."""
    result, _ = run({S1: {"c1": 0.8}, S2: {"c2": 0.7}, S3: {"c3": 0.5}, S4: {"c4": 0.2}})
    assert statuses(result) == {
        "c1": "detected",
        "c2": "detected",
        "c3": "uncertain",
        "c4": "not_detected",
    }
    assert (result.detected, result.uncertain, result.not_detected) == (2, 1, 1)
    assert result.status is EvaluationStatus.EVALUATED
    assert result.index_status is IndexStatus.RELEASED
    assert result.coverage_index == 50.0
    assert result.mark is None


def test_index_uses_weights_and_gives_uncertain_no_credit() -> None:
    body = rubric()
    body["concepts"][0]["weight"] = 2
    result, _ = run({S1: {"c1": 0.8}, S2: {"c2": 0.7}, S3: {"c3": 0.5}}, body=body)
    assert result.coverage_index == pytest.approx(100 * 3 / 5, abs=0.05)


def test_before_the_gate_passes_the_index_is_null() -> None:
    result, _ = run(
        {S1: {"c1": 0.9}, S2: {"c2": 0.9}, S3: {"c3": 0.9}, S4: {"c4": 0.9}},
        config=EvaluatorConfig(),
    )
    assert result.status is EvaluationStatus.EVALUATED
    assert result.index_status is IndexStatus.VALIDATION_PENDING
    assert result.coverage_index is None
    assert result.detected == 4  # feedback is still given


def test_evidence_points_into_the_original_answer() -> None:
    answer = "  " + S1 + "\n\n" + S2 + "   " + S3 + " " + S4
    result, _ = run({S2: {"c2": 0.8}}, answer=answer)
    c2 = next(c for c in result.concepts if c.concept_id == "c2")
    assert answer[c2.evidence.start : c2.evidence.end] == c2.evidence.text
    assert answer[c2.evidence.focus_start : c2.evidence.focus_end] == S2
    assert c2.similarity == pytest.approx(0.8, abs=1e-4)
    assert c2.matched_target in {"Expected point 2", "topic 2"}


def test_more_than_a_quarter_uncertain_abstains_even_with_the_gate() -> None:
    result, _ = run({S1: {"c1": 0.8}, S2: {"c2": 0.5}, S3: {"c3": 0.5}})
    assert result.status is EvaluationStatus.ABSTAINED
    assert result.index_status is IndexStatus.ABSTAINED
    assert result.coverage_index is None
    assert [r.code for r in result.reasons] == ["too_many_uncertain"]
    assert result.detected == 1  # concept feedback with evidence remains


def test_prompt_outside_the_validated_set_abstains() -> None:
    config = EvaluatorConfig(index_gate_passed=True, validated_rubric_ids=frozenset({"OTHER"}))
    result, _ = run({S1: {"c1": 0.8}}, config=config)
    assert "prompt_not_validated" in [r.code for r in result.reasons]
    assert result.coverage_index is None


def test_short_answer_gets_feedback_but_no_index() -> None:
    body = rubric()
    result, _ = run({S1: {"c1": 0.8}}, body=body, answer=S1)
    assert result.status is EvaluationStatus.ABSTAINED
    assert "short_answer" in [r.code for r in result.reasons]
    assert result.concepts[0].status is ConceptStatus.DETECTED


# --- Cautions: rubric rules and the built-in negation guard -----------------------------


def test_rubric_caution_rule_makes_the_concept_uncertain_and_abstains() -> None:
    body = rubric()
    body["concepts"][1]["caution_rules"] = [
        {"id": "wrong-year", "kind": "NUMERIC_VARIANT", "phrase": "in 1930"}
    ]
    s2 = "The second part says the resolution was passed in 1930 at a large session."
    answer = " ".join([S1, s2, S3, S4])
    result, _ = run({S1: {"c1": 0.8}, s2: {"c2": 0.9}}, body=body, answer=answer)
    c2 = result.concepts[1]
    assert c2.status is ConceptStatus.UNCERTAIN
    assert c2.caution_rule_ids == ["wrong-year"]
    assert result.status is EvaluationStatus.ABSTAINED
    assert "caution_rule" in [r.code for r in result.reasons]


def test_caution_phrases_match_whole_words_ignoring_case_and_spacing() -> None:
    body = rubric()
    body["concepts"][1]["caution_rules"] = [
        {"id": "wrong-year", "kind": "NUMERIC_VARIANT", "phrase": "in 1930"}
    ]
    for text, fires in [
        ("The second part says it happened IN   1930 at the large session here.", True),
        ("The second part says it happened in 19300 at the large session here.", False),
        ("The second part says it happened within 1930s debates at the session.", False),
    ]:
        answer = " ".join([S1, text, S3, S4])
        result, _ = run({text: {"c2": 0.9}}, body=body, answer=answer)
        assert (result.concepts[1].caution_rule_ids == ["wrong-year"]) is fires, text


def test_negated_evidence_is_uncertain_not_detected() -> None:
    negated = "The second part says the League did not demand any separate homeland then."
    answer = " ".join([S1, negated, S3, S4])
    result, _ = run({S1: {"c1": 0.8}, negated: {"c2": 0.9}}, answer=answer)
    c2 = result.concepts[1]
    assert c2.status is ConceptStatus.UNCERTAIN
    assert c2.caution_rule_ids == [NEGATION_RULE_ID]
    gap = next(g for g in result.gaps if g.concept_id == "c2")
    assert gap.evidence is not None and "may state this point differently" in gap.message


def test_negation_guard_can_be_turned_off() -> None:
    negated = "The second part says the League did not demand any separate homeland then."
    answer = " ".join([S1, negated, S3, S4])
    config = EvaluatorConfig(index_gate_passed=True, negation_guard=False)
    result, _ = run({negated: {"c2": 0.9}}, answer=answer, config=config)
    assert result.concepts[1].status is ConceptStatus.DETECTED


def test_not_only_is_not_treated_as_negation() -> None:
    emphatic = "The second part shows it was not only a demand but also a clear goal."
    answer = " ".join([S1, emphatic, S3, S4])
    result, _ = run({emphatic: {"c2": 0.9}}, answer=answer)
    assert result.concepts[1].status is ConceptStatus.DETECTED


# --- Gaps ------------------------------------------------------------------------------


def test_gaps_say_not_detected_and_link_resources() -> None:
    body = rubric()
    body["concepts"][3]["resource_ids"] = ["a" * 24]
    result, _ = run({S1: {"c1": 0.8}, S2: {"c2": 0.8}, S3: {"c3": 0.8}}, body=body)
    [gap] = result.gaps
    assert gap.concept_id == "c4" and gap.status is ConceptStatus.NOT_DETECTED
    assert gap.message.startswith("Not detected")
    assert "absent" not in gap.message.replace("does not prove it is absent", "")
    assert gap.resource_ids == ["a" * 24] and gap.no_resource_available is False
    assert gap.evidence is None


def test_a_concept_without_resources_says_so() -> None:
    result, _ = run({})
    assert all(g.no_resource_available for g in result.gaps)


# --- Unsupported input and unsupported prompts -----------------------------------------


def test_keyword_stuffed_answer_gets_guidance_only_and_no_encoder_call() -> None:
    body = rubric()
    answer = "topic 1 topic 2 topic 3 topic 4 topic 1 topic 2 topic 3 topic 4 keywords only"
    result, encoder = run({answer: {"c1": 0.99, "c2": 0.99}}, body=body, answer=answer)
    assert result.status is EvaluationStatus.UNSUPPORTED_INPUT
    assert result.coverage_index is None
    assert {c.status for c in result.concepts} == {ConceptStatus.NOT_ASSESSED}
    assert result.guidance and result.detected == 0
    assert encoder.calls == []


@pytest.mark.parametrize("key", ["ESSAY-HUMAN-1", "PRECIS-HUMAN-1"])
def test_essay_and_precis_are_never_auto_graded(key) -> None:
    body = fixture_rubric(key)
    result = evaluate_answer("A long essay. " * 50, body, "ENG-ESSAY")  # no encoder needed
    assert result.status is EvaluationStatus.NOT_SUPPORTED
    assert result.reasons[0].code == "human_marked_type"
    assert result.concepts == [] and result.coverage_index is None and result.mark is None


def test_subjects_outside_the_pilot_are_not_supported() -> None:
    result = evaluate_answer(ANSWER, rubric(), "GSA")
    assert result.status is EvaluationStatus.NOT_SUPPORTED
    assert result.reasons[0].code == "subject_not_in_pilot"


def test_without_the_model_a_supported_answer_raises_never_scores() -> None:
    # SEMANTIC_MODEL_ENABLED defaults to off: the caller reports "feedback unavailable".
    with pytest.raises(ModelUnavailableError):
        evaluate_answer(ANSWER, rubric(), "CA")


# --- Fixture rubrics and adversarial fixture answers -----------------------------------


@pytest.mark.parametrize(
    "case",
    [c for c in answer_cases() if c["expect"].get("status") == "UNSUPPORTED_INPUT"],
    ids=lambda c: c["key"],
)
def test_fixture_stuffed_and_repeated_answers_are_unsupported(case) -> None:
    body = fixture_rubric(case["rubric"])
    result = evaluate_answer(case["answer"], body, body["subject"])  # never reaches the model
    assert result.status is EvaluationStatus.UNSUPPORTED_INPUT
    assert set(case["expect"]["reasons"]) <= {r.code for r in result.reasons}


@pytest.mark.parametrize(
    "case",
    [c for c in answer_cases() if c["kind"] in ("good", "negated", "irrelevant")],
    ids=lambda c: c["key"],
)
def test_fixture_prose_answers_pass_the_input_checks(case) -> None:
    body = fixture_rubric(case["rubric"])
    result, _ = run({}, body=body, answer=case["answer"], code=body["subject"])
    assert result.status is not EvaluationStatus.UNSUPPORTED_INPUT


@pytest.mark.parametrize(
    "key", ["PA-DESC-1", "PA-DESC-2", "PA-DESC-3", "CA-DESC-1", "CA-DESC-2", "CA-DESC-3"]
)
def test_fixture_model_answers_pass_the_input_checks(key) -> None:
    body = fixture_rubric(key)
    result, _ = run({}, body=body, answer=body["model_answer"], code=body["subject"])
    assert result.status is not EvaluationStatus.UNSUPPORTED_INPUT
    assert result.versions.rubric_id == key and result.versions.concepts_hash


def test_concept_vectors_are_encoded_once_per_rubric_version() -> None:
    body = rubric()
    encoder = ScriptedEncoder(body, {})
    evaluate_answer(ANSWER, body, "PA", encoder=encoder)
    evaluate_answer(ANSWER + " Extra.", body, "PA", encoder=encoder)
    target_calls = [c for c in encoder.calls if "topic 1" in c]
    assert len(target_calls) == 1


def test_vector_cache_evicts_the_oldest_entry() -> None:
    cache = ConceptVectorCache(max_entries=1)
    encoder = ScriptedEncoder(rubric(), {})
    cache.get_or_encode(encoder, "h1", ["topic 1"])
    cache.get_or_encode(encoder, "h2", ["topic 1"])
    cache.get_or_encode(encoder, "h1", ["topic 1"])
    assert len(encoder.calls) == 3
