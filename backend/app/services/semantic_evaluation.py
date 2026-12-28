"""M05 evaluation core: concept coverage feedback for one written answer (SRS 4.9, Alg. 5.3).

The assessment worker calls this pure evaluation step through assessment_semantic.
It accepts an answer and a frozen rubric snapshot without reading learner records.

What it does, in order:
1. Support check. Only semantic rubric types (descriptive, analytical, comprehension) in the
   pilot subjects (Pakistan Affairs `PA`, Current Affairs `CA`) are AI-assessed. Essay and
   précis are never auto-graded: they come back `NOT_SUPPORTED`.
2. Input checks (`answer_checks`). Keyword lists and repetitive text are "unsupported input"
   and get guidance only, no concept statuses, so stuffing cannot earn "detected".
3. spaCy sentences + token-bounded windows; MiniLM vectors (`app/ai`).
4. For each concept, the best cosine over its description/aliases and the answer's windows
   and sentences, with the original evidence span.
5. Status: detected if s >= t_high, not detected if s < t_low, else uncertain. A rubric
   caution rule in the evidence window, or a negation in the evidence sentence, makes a
   would-be detection uncertain.
6. Gaps: every concept not detected or uncertain, with its resources ("not detected", never
   "absent").
7. Answer-level abstention and the release gate. The numeric index is null unless the
   configuration passed the held-out gate AND the answer did not abstain. `mark` is always
   null: a coverage index is not an examination mark, and there is never a fallback 0.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from typing import Any, Literal

import numpy as np
from pydantic import BaseModel

from app.ai import text_windows
from app.ai.encoder import SentenceEncoder, concept_vectors, get_encoder
from app.schemas.rubrics import SEMANTIC_SUBJECT_CODES, SEMANTIC_TYPES, Concept
from app.services import answer_checks
from app.services.claim_checks import ADVICE, conflicts, lahore_checks as lahore_checks, supported_checks, topic_example
from app.services.rubric_admin_service import concepts_hash as rubric_concepts_hash


@dataclass(frozen=True)
class EvaluatorConfig:
    """A versioned, locked configuration (SRS 6.8). Store `config_id` with every result.

    The thresholds are the lowest pair on the SRS grid and are PROVISIONAL: they have not been
    tuned on development answers yet (data item D8). `index_gate_passed` stays False until
    the held-out experiment meets precision >= 0.80, recall >= 0.60, eligibility >= 0.60.
    """

    config_id: str = "m05-context-3"
    t_low: float = 0.35
    t_high: float = 0.60
    max_uncertain_ratio: float = 0.25  # abstain when MORE than this share is uncertain
    window_tokens: int = 180
    overlap_tokens: int = 30
    index_gate_passed: bool = False
    # Rubric ids the gate was validated on. None: every supported rubric.
    validated_rubric_ids: frozenset[str] | None = None
    negation_guard: bool = True  # built-in rule id "builtin:negation"
    checks: answer_checks.CheckLimits = answer_checks.CheckLimits()

    def __post_init__(self) -> None:
        if not 0 <= self.t_low < self.t_high <= 1:
            raise ValueError("need 0 <= t_low < t_high <= 1")


DEFAULT_CONFIG = EvaluatorConfig()
NEGATION_RULE_ID = "builtin:negation"


class EvaluationStatus(StrEnum):
    EVALUATED = "EVALUATED"  # concept statuses with evidence; no abstention
    ABSTAINED = "ABSTAINED"  # concept statuses with evidence; index withheld
    UNSUPPORTED_INPUT = "UNSUPPORTED_INPUT"  # guidance only (SRS Table 138, rule 2)
    NOT_SUPPORTED = "NOT_SUPPORTED"  # prompt outside the AI pilot: no AI feedback


class IndexStatus(StrEnum):
    RELEASED = "RELEASED"
    VALIDATION_PENDING = "VALIDATION_PENDING"  # gate not passed yet: feedback only
    ABSTAINED = "ABSTAINED"
    NOT_SUPPORTED = "NOT_SUPPORTED"


class ConceptStatus(StrEnum):
    DETECTED = "detected"
    UNCERTAIN = "uncertain"
    NOT_DETECTED = "not_detected"
    NOT_ASSESSED = "not_assessed"  # unsupported input: no claim either way


class Evidence(BaseModel):
    """Offsets into the original answer: `answer[start:end] == text`."""

    start: int
    end: int
    text: str
    # The single sentence inside the window that matched best (same as the window when the
    # window is one sentence). The negation guard reads this sentence.
    focus_start: int
    focus_end: int


class ConceptResult(BaseModel):
    concept_id: str
    description: str
    weight: float
    status: ConceptStatus
    # A similarity signal, not a probability of correctness (FR-026).
    similarity: float | None = None
    matched_target: str | None = None  # the description or alias that matched best
    evidence: Evidence | None = None
    warning_start: int | None = None
    warning_end: int | None = None
    caution_rule_ids: list[str] = []  # rubric rule ids and/or "builtin:negation"
    resource_ids: list[str] = []
    no_resource_available: bool = False


class Gap(BaseModel):
    concept_id: str
    description: str
    status: Literal[ConceptStatus.UNCERTAIN, ConceptStatus.NOT_DETECTED, ConceptStatus.NOT_ASSESSED]
    message: str
    evidence: Evidence | None = None
    resource_ids: list[str] = []
    no_resource_available: bool = False


class Reason(BaseModel):
    code: str
    detail: str


class Versions(BaseModel):
    config_id: str
    model_id: str | None
    rubric_id: str | None
    rubric_version: int | None
    concepts_hash: str | None
    t_low: float
    t_high: float


class SemanticEvaluation(BaseModel):
    method: Literal["SEMANTIC_FEEDBACK"] = "SEMANTIC_FEEDBACK"
    status: EvaluationStatus
    index_status: IndexStatus
    coverage_index: float | None = None  # 0..100, formative concept coverage only
    mark: None = None  # never an examination mark
    detected: int = 0
    uncertain: int = 0
    not_detected: int = 0
    concepts: list[ConceptResult] = []
    gaps: list[Gap] = []
    reasons: list[Reason] = []  # why it abstained / was unsupported
    guidance: str | None = None
    versions: Versions


@dataclass(frozen=True)
class _Rubric:
    rubric_id: str | None
    version: int | None
    question_type: str
    concepts: list[Concept]
    concepts_hash: str


def _parse_rubric(rubric: Mapping[str, Any]) -> _Rubric:
    concepts = [Concept.model_validate(c) for c in rubric.get("concepts") or []]
    question_type = str(rubric.get("question_type", ""))
    stored_hash = rubric.get("concepts_hash")
    if not stored_hash:  # fixtures and tests: same formula as the server
        stored_hash = rubric_concepts_hash(
            question_type, [c.model_dump(mode="json") for c in concepts]
        )
    rubric_id = rubric.get("rubric_id") or rubric.get("_id") or rubric.get("id")
    version = rubric.get("version")
    return _Rubric(
        rubric_id=str(rubric_id) if rubric_id is not None else None,
        version=int(version) if version is not None else None,
        question_type=question_type,
        concepts=concepts,
        concepts_hash=str(stored_hash),
    )


def _versions(rubric: _Rubric, config: EvaluatorConfig, model_id: str | None) -> Versions:
    return Versions(
        config_id=config.config_id,
        model_id=model_id,
        rubric_id=rubric.rubric_id,
        rubric_version=rubric.version,
        concepts_hash=rubric.concepts_hash,
        t_low=config.t_low,
        t_high=config.t_high,
    )


def _phrase_pattern(phrase: str) -> re.Pattern[str]:
    """SRS 4.9: case-insensitive whole phrase; any run of whitespace between words."""
    body = r"\s+".join(re.escape(word) for word in phrase.split())
    return re.compile(rf"(?<!\w){body}(?!\w)", re.IGNORECASE)


def _not_supported(rubric: _Rubric, subject_code: str, config: EvaluatorConfig) -> Reason | None:
    if rubric.question_type not in SEMANTIC_TYPES:
        return Reason(
            code="human_marked_type",
            detail=f"{rubric.question_type or 'This'} answers are not machine-graded; "
            "they get task checks and human review only.",
        )
    if subject_code not in SEMANTIC_SUBJECT_CODES:
        return Reason(
            code="subject_not_in_pilot",
            detail="AI feedback covers Pakistan Affairs and Current Affairs only.",
        )
    if not rubric.concepts:
        return Reason(code="no_concepts", detail="The rubric has no concepts to look for.")
    return None


def _resource_fields(concept: Concept) -> dict[str, Any]:
    return {
        "resource_ids": list(concept.resource_ids),
        "no_resource_available": not concept.resource_ids,
    }


@dataclass(frozen=True)
class _Unit:
    """A window or a single sentence the concepts are compared with."""

    span: text_windows.Span
    sentence_ids: tuple[int, ...]


def _units(
    answer: text_windows.AnalysedAnswer, encoder: SentenceEncoder, config: EvaluatorConfig
) -> list[_Unit]:
    budget = min(config.window_tokens, encoder.max_tokens - 2)
    windows = text_windows.build_windows(
        answer, encoder.count_tokens, budget, config.overlap_tokens
    )
    units = [_Unit(w, w.sentence_ids) for w in windows]
    seen = {(u.span.start, u.span.end) for u in units}
    # Single sentences too: a short alias matches a focused sentence better than a long
    # window, and the evidence shown is then just that sentence.
    for i, sent in enumerate(answer.sentences):
        fits = encoder.count_tokens(sent.encoder_text) <= budget
        if fits and (sent.start, sent.end) not in seen:
            units.append(_Unit(sent, (i,)))
    return units


def claim_cautions(description: str, focus: str, sentences: list[str]) -> list[str]:
    """Conservative pilot flags. These are reasons to check a claim, never proof of error."""
    target = description.casefold()
    reasons = []
    if re.search(
        r"\b(is|are|was|were)\s+(?:very |really |extremely )?"
        r"(?:important|significant|essential|crucial|vital)\s*[.!?]*$",
        focus,
        re.I,
    ):
        reasons.append("mention_only")
    if "1940" in target and "lahore" in target and (
        not re.search(r"\b(?:lahore|resolution|muslim league)\b", focus, re.I)
        or not re.search(r"\b1940\b", focus)
    ):
        reasons.append("missing_context")
    for sentence in sentences:
        reasons.extend(conflicts(description, sentence))
    return list(dict.fromkeys(reasons))


def _match_concept(
    concept: Concept,
    targets: list[str],
    sims: np.ndarray,  # rows: this concept's targets; columns: units
    units: list[_Unit],
    answer: text_windows.AnalysedAnswer,
    sentence_col: dict[int, int],
    config: EvaluatorConfig,
) -> ConceptResult:
    row, col = np.unravel_index(int(np.argmax(sims)), sims.shape)
    score = float(sims[row, col])
    unit = units[col]
    focus = unit.span
    if len(unit.sentence_ids) > 1:  # narrow to the best sentence inside the window
        best = max(unit.sentence_ids, key=lambda i: sims[row, sentence_col[i]])
        focus = answer.sentences[best]
    evidence = Evidence(
        start=unit.span.start,
        end=unit.span.end,
        text=unit.span.text,
        focus_start=focus.start,
        focus_end=focus.end,
    )

    cautions = [
        rule.id
        for rule in concept.caution_rules
        if _phrase_pattern(rule.phrase).search(unit.span.text)
    ]
    # Keep the true nearest neighbour for audit. A second, contradictory sentence
    # can be less similar, so record its own offsets independently of the match.
    warning = None
    if score >= config.t_low:
        cautions.extend(claim_cautions(concept.description, focus.text, []))
    example = None
    for sentence in answer.sentences:
        # A narrowly scoped factual disagreement is still useful when the statement
        # is a poor paraphrase of a broad rubric concept. Never increase its cosine.
        if score >= config.t_low:
            flags = conflicts(concept.description, sentence.text)
        else:
            flags = [key for key, _ in supported_checks(sentence.text, concept=concept.description)]
            if example is None and topic_example(concept.description, sentence.text):
                example = sentence
        if flags:
            if warning is None:
                warning = sentence
                cautions = flags + cautions
            else:
                cautions.extend(flags)
    if example and warning is None and not cautions:
        warning = example
        cautions.append("example_only")
    if config.negation_guard and score >= config.t_low and _negated(answer, focus):
        cautions.append(NEGATION_RULE_ID)

    return ConceptResult(
        concept_id=concept.id,
        description=concept.description,
        weight=concept.weight,
        status=concept_status(score, bool(cautions), config),
        similarity=round(score, 4),
        matched_target=targets[row],
        evidence=evidence,
        warning_start=warning.start if warning else None,
        warning_end=warning.end if warning else None,
        caution_rule_ids=list(dict.fromkeys(cautions)),
        **_resource_fields(concept),
    )


def concept_status(score: float, caution: bool, config: EvaluatorConfig) -> ConceptStatus:
    """SRS 4.9: detected if s >= t_high and no caution; not detected if s < t_low; else
    uncertain. A caution always gives uncertain, even on a low score."""
    if caution:
        return ConceptStatus.UNCERTAIN
    if score >= config.t_high:
        return ConceptStatus.DETECTED
    if score < config.t_low:
        return ConceptStatus.NOT_DETECTED
    return ConceptStatus.UNCERTAIN


def _negated(answer: text_windows.AnalysedAnswer, focus: text_windows.Span) -> bool:
    return any(
        focus.start <= start < focus.end for sent in answer.sentences for start, _ in sent.negations
    )


def _gap(result: ConceptResult) -> Gap | None:
    if result.status is ConceptStatus.DETECTED:
        return None
    if result.status is ConceptStatus.UNCERTAIN:
        if result.caution_rule_ids:
            message = (
                "A related passage was found, but it may state this point differently "
                "(for example negated or with a different figure). Check it against the notes."
            )
        else:
            message = "A related passage was found, but the match is uncertain."
    elif result.status is ConceptStatus.NOT_DETECTED:
        message = "Not detected by the matcher. This does not prove it is absent."
    else:
        message = "Not assessed: write the answer in full sentences to get feedback."
    suggestions = ADVICE
    for rule in result.caution_rule_ids:
        if rule in suggestions:
            message = suggestions[rule]
            break
    return Gap(
        concept_id=result.concept_id,
        description=result.description,
        status=result.status,
        message=message,
        evidence=result.evidence if result.status is ConceptStatus.UNCERTAIN else None,
        resource_ids=result.resource_ids,
        no_resource_available=result.no_resource_available,
    )


def _abstention_reasons(
    rubric: _Rubric,
    results: list[ConceptResult],
    input_notes: list[answer_checks.Finding],
    config: EvaluatorConfig,
) -> list[Reason]:
    reasons = [Reason(code=n.code, detail=n.detail) for n in input_notes]
    uncertain = sum(r.status is ConceptStatus.UNCERTAIN for r in results)
    if uncertain / len(results) > config.max_uncertain_ratio:
        reasons.append(
            Reason(
                code="too_many_uncertain",
                detail=f"{uncertain} of {len(results)} concepts are uncertain.",
            )
        )
    rubric_rules = sorted(
        {rule for r in results for rule in r.caution_rule_ids if rule != NEGATION_RULE_ID}
    )
    if rubric_rules:
        reasons.append(
            Reason(code="caution_rule", detail="Caution rule matched: " + ", ".join(rubric_rules))
        )
    if (
        config.index_gate_passed
        and config.validated_rubric_ids is not None
        and (rubric.rubric_id not in config.validated_rubric_ids)
    ):
        reasons.append(
            Reason(code="prompt_not_validated", detail="This prompt is outside the validated set.")
        )
    return reasons


def _coverage_index(results: list[ConceptResult]) -> float:
    """SRS 4.9: 100 x sum(w_i x detected_i) / sum(w_i). Uncertain earns no credit."""
    total = sum(r.weight for r in results)
    detected = sum(r.weight for r in results if r.status is ConceptStatus.DETECTED)
    return round(100 * detected / total, 1)


def evaluate_answer(
    answer_text: str,
    rubric: Mapping[str, Any],
    subject_code: str,
    *,
    encoder: SentenceEncoder | None = None,
    config: EvaluatorConfig = DEFAULT_CONFIG,
    prompt: str = "",
) -> SemanticEvaluation:
    """Evaluate one answer against a rubric snapshot.

    `rubric` is the rubric version document (as stored, or a fixture); `subject_code` is the
    question's subject code (`PA`, `CA`, ...). Raises `ModelUnavailableError` when spaCy is
    missing, or when the answer needs the encoder and it is disabled or missing: the caller
    reports "feedback unavailable", never a score.
    """
    parsed = _parse_rubric(rubric)
    unsupported = _not_supported(parsed, subject_code, config)
    if unsupported is not None:
        return SemanticEvaluation(
            status=EvaluationStatus.NOT_SUPPORTED,
            index_status=IndexStatus.NOT_SUPPORTED,
            reasons=[unsupported],
            versions=_versions(parsed, config, None),
        )

    analysed = text_windows.analyse(answer_text) if answer_text.strip() else None
    blocking, notes = answer_checks.check(answer_text, analysed, parsed.concepts, config.checks)
    if prompt:
        def words(value: str) -> list[str]:
            return re.findall(r"\w+", value.casefold())
        prompt_words = words(re.sub(r"^\[Pilot[^]]+\]", "", prompt))
        response_words = words(answer_text)
        if len(prompt_words) >= 4 and response_words and (
            " ".join(response_words) in " ".join(prompt_words)
            or (len(response_words) >= 6 and len(set(response_words) - set(prompt_words)) < 2)
        ):
            blocking.insert(0, answer_checks.Finding("copied_prompt", "Put the question in your own words, then give a reason and a supporting example."))
    if blocking:
        return _guidance_only(parsed, blocking, config)
    assert analysed is not None  # blank answers are blocking findings

    encoder = encoder or get_encoder()
    units = _units(analysed, encoder, config)
    unit_vectors = encoder.encode([u.span.encoder_text for u in units])
    target_lists = [[c.description, *c.aliases] for c in parsed.concepts]
    flat = [t for targets in target_lists for t in targets]
    target_vectors = concept_vectors.get_or_encode(encoder, parsed.concepts_hash, flat)
    sims = target_vectors @ unit_vectors.T
    sentence_col = {u.sentence_ids[0]: i for i, u in enumerate(units) if len(u.sentence_ids) == 1}

    results: list[ConceptResult] = []
    row = 0
    for concept, targets in zip(parsed.concepts, target_lists, strict=True):
        block = sims[row : row + len(targets)]
        row += len(targets)
        results.append(
            _match_concept(concept, targets, block, units, analysed, sentence_col, config)
        )

    if prompt and all(c.status == ConceptStatus.NOT_DETECTED for c in results):
        return _guidance_only(parsed, [answer_checks.Finding(
            "off_topic", "I could not connect the answer to this question. State your position and give an example, or request a review for a different argument."
        )], config)
    reasons = _abstention_reasons(parsed, results, notes, config)
    if reasons:
        status, index_status = EvaluationStatus.ABSTAINED, IndexStatus.ABSTAINED
    elif config.index_gate_passed:
        status, index_status = EvaluationStatus.EVALUATED, IndexStatus.RELEASED
    else:
        status, index_status = EvaluationStatus.EVALUATED, IndexStatus.VALIDATION_PENDING
    return SemanticEvaluation(
        status=status,
        index_status=index_status,
        coverage_index=_coverage_index(results) if index_status is IndexStatus.RELEASED else None,
        detected=sum(r.status is ConceptStatus.DETECTED for r in results),
        uncertain=sum(r.status is ConceptStatus.UNCERTAIN for r in results),
        not_detected=sum(r.status is ConceptStatus.NOT_DETECTED for r in results),
        concepts=results,
        gaps=[g for g in map(_gap, results) if g is not None],
        reasons=reasons,
        versions=_versions(parsed, config, encoder.model_id),
    )


def _guidance_only(
    rubric: _Rubric, findings: list[answer_checks.Finding], config: EvaluatorConfig
) -> SemanticEvaluation:
    """Unsupported input: list the expected points as not assessed, with their resources."""
    results = [
        ConceptResult(
            concept_id=c.id,
            description=c.description,
            weight=c.weight,
            status=ConceptStatus.NOT_ASSESSED,
            **_resource_fields(c),
        )
        for c in rubric.concepts
    ]
    return SemanticEvaluation(
        status=EvaluationStatus.UNSUPPORTED_INPUT,
        index_status=IndexStatus.ABSTAINED,
        concepts=results,
        gaps=[g for g in map(_gap, results) if g is not None],
        reasons=[Reason(code=f.code, detail=f.detail) for f in findings],
        guidance=findings[0].detail
        if findings[0].code in ("unsupported_script", "copied_prompt", "off_topic")
        else "Write the answer as connected sentences that explain each point. "
        "Lists of keywords or repeated text cannot be assessed.",
        versions=_versions(rubric, config, None),
    )
