"""Run frozen rubrics or prompt-based estimation, preserving private evidence and retries."""

from typing import Any

from bson import ObjectId
from bson.errors import InvalidId

from app.ai.errors import ModelUnavailableError
from app.config import get_settings
from app.repositories import resources, subjects
from app.services import practice_marks, semantic_evaluation as m05

FEEDBACK_READY = "FEEDBACK_READY"
GUIDANCE_ONLY = "GUIDANCE_ONLY"
FEEDBACK_UNAVAILABLE = "FEEDBACK_UNAVAILABLE"
CONFIG_ID = m05.DEFAULT_CONFIG.config_id


def _object_id(value: Any) -> ObjectId | None:
    if isinstance(value, ObjectId):
        return value
    try:
        return ObjectId(str(value))
    except (InvalidId, TypeError):
        return None


def _subject_code(subject_id: Any) -> str | None:
    """The question's subject code (`PA`, `CA`, ...): M05 runs only on the pilot subjects."""
    oid = _object_id(subject_id) if subject_id is not None else None
    subject = subjects.find_by_id(oid) if oid is not None else None
    return subject.get("code") if subject else None


def _rubric_for_m05(rubric: dict[str, Any]) -> dict[str, Any]:
    """Stored rubrics keep concept `resource_ids` as ObjectIds (API-30); the M05 core reads
    the contract shape, where they are strings."""
    concepts = [
        {**c, "resource_ids": [str(r) for r in c.get("resource_ids") or []]}
        for c in rubric.get("concepts") or []
    ]
    return {**rubric, "concepts": concepts}


def _unavailable(item: dict[str, Any], message: str, reason: m05.Reason) -> dict[str, Any]:
    return {
        **item,
        "item_status": FEEDBACK_UNAVAILABLE,
        "index_status": m05.IndexStatus.NOT_SUPPORTED.value,
        "feedback": [message],
        "assessment": {
            "evaluation_status": None,
            "reasons": [reason.model_dump()],
            "guidance": None,
            "versions": None,
        },
    }


def _published_links(ids: set[str]) -> dict[str, dict[str, Any]]:
    object_ids = [oid for oid in map(_object_id, ids) if oid is not None]
    if not object_ids:
        return {}
    return {
        str(doc["_id"]): {"id": str(doc["_id"]), "title": doc.get("title"), "type": doc.get("type")}
        for doc in resources.find_published_by_ids(object_ids)
    }


def _concept(result: m05.ConceptResult, links: dict[str, dict]) -> dict[str, Any]:
    shown = result.status in (m05.ConceptStatus.DETECTED, m05.ConceptStatus.UNCERTAIN)
    evidence = result.evidence if shown else None
    return {
        "id": result.concept_id,
        "description": result.description,
        "status": result.status.value,
        # The exact passage shown to the student: the best-matching sentence.
        "start": evidence.focus_start if evidence else None,
        "end": evidence.focus_end if evidence else None,
        "warning_start": result.warning_start,
        "warning_end": result.warning_end,
        "window_start": evidence.start if evidence else None,
        "window_end": evidence.end if evidence else None,
        "caution": bool(result.caution_rule_ids),
        "caution_rule_ids": result.caution_rule_ids,
        # Kept for audit and tuning (FR-026: a signal, not a probability); not sent by API-18.
        "similarity": result.similarity,
        "matched_target": result.matched_target,
        "resource_links": [links[r] for r in result.resource_ids if r in links],
    }


def _gap(gap: m05.Gap, links: dict[str, dict]) -> dict[str, Any]:
    published = [links[r] for r in gap.resource_ids if r in links]
    return {
        "concept_id": gap.concept_id,
        "description": gap.description,
        "status": gap.status.value,
        "message": gap.message,
        "resource_links": published,
        "no_resource_available": not published,
    }


def to_item(item: dict[str, Any], result: m05.SemanticEvaluation) -> dict[str, Any]:
    """Copy an M05 result into a SEMANTIC_FEEDBACK result item with a formative mark."""
    if result.status is m05.EvaluationStatus.NOT_SUPPORTED:
        reason = (
            result.reasons[0]
            if result.reasons
            else m05.Reason(code="not_supported", detail="Not supported.")
        )
        return _unavailable(item, reason.detail, reason)
    links = _published_links({r for c in result.concepts for r in c.resource_ids})
    gaps = [_gap(g, links) for g in result.gaps]
    seen: dict[str, dict] = {}
    for gap in gaps:
        for link in gap["resource_links"]:
            seen.setdefault(link["id"], link)
    ready = result.status is not m05.EvaluationStatus.UNSUPPORTED_INPUT
    mark, feedback = practice_marks.rubric_score(result, float(item["max_mark"]))
    return {
        **item,
        "item_status": FEEDBACK_READY if ready else GUIDANCE_ONLY,
        "mark": mark,
        "coverage_index": result.coverage_index,
        "index_status": result.index_status.value,
        "concepts": [_concept(c, links) for c in result.concepts],
        "gaps": gaps,
        "resource_links": list(seen.values()),
        "feedback": feedback,
        "assessment": {
            "evaluation_status": result.status.value,
            "reasons": [r.model_dump() for r in result.reasons],
            "guidance": result.guidance,
            "versions": result.versions.model_dump(),
        },
    }


MODEL_FAILED_MESSAGE = (
    "Written feedback could not be produced: the feedback model failed on this server, "
    "even after retrying. Your answer is saved. It has not been marked and is not counted "
    "as zero. Your other answers are marked as usual."
)


def _model_failed(item: dict[str, Any], exc: Exception) -> dict[str, Any]:
    detail = f"The feedback model failed ({type(exc).__name__}) after the worker's retries."
    return _unavailable(item, MODEL_FAILED_MESSAGE, m05.Reason(code="model_failed", detail=detail))


def evaluate(
    snapshot: dict[str, Any], text: str, item: dict[str, Any], *, final_try: bool = False
) -> dict[str, Any]:
    """Fill in `item` (a descriptive result item) for one answer.

    A model failure raises `TransientEvaluationError` (the worker retries the attempt), except
    on the worker's last try, where it gives a `model_failed` FEEDBACK_UNAVAILABLE item.
    """
    from app.services.assessment_rules import TransientEvaluationError  # import cycle

    unavailable = "Written feedback is not available for this question."
    if (not snapshot.get("rubric") and snapshot.get("rubric_state") in (None, "NOT_APPLICABLE")
            and snapshot.get("prompt")):
        if not get_settings().semantic_model_enabled:
            return _unavailable(item, unavailable, m05.Reason(code="model_disabled", detail="Model disabled."))
        try:
            return practice_marks.open_response(item, text, snapshot["prompt"])
        except Exception as exc:
            if final_try:
                return _model_failed(item, exc)
            raise TransientEvaluationError("Prompt evaluation failed") from exc
    if snapshot.get("rubric_state") != "OK" or not snapshot.get("rubric"):
        # docs/modules/M05.md: a missing, unpublished or mismatched rubric means
        # "feedback unavailable", never a mark of 0.
        reason = m05.Reason(code="rubric_unavailable", detail=str(snapshot.get("rubric_state")))
        return _unavailable(item, unavailable, reason)
    code = _subject_code(snapshot.get("subject_id"))
    if code is None:
        reason = m05.Reason(code="unknown_subject", detail="The question's subject was not found.")
        return _unavailable(item, unavailable, reason)
    try:
        result = m05.evaluate_answer(text, _rubric_for_m05(snapshot["rubric"]), code, prompt=snapshot.get("prompt", ""))
    except ModelUnavailableError as exc:
        if not get_settings().semantic_model_enabled:
            message = "Written feedback is switched off on this server. Your answer is saved."
            reason = m05.Reason(code="model_disabled", detail="SEMANTIC_MODEL_ENABLED is off.")
            return _unavailable(item, message, reason)
        if final_try:
            return _model_failed(item, exc)
        raise TransientEvaluationError(str(exc)) from exc
    except (KeyError, TypeError, ValueError):
        raise  # a malformed rubric or input: M09 gives this one question an ERROR item
    except Exception as exc:  # the model broke while running (torch, memory, tokenizer ...)
        if final_try:
            return _model_failed(item, exc)
        raise TransientEvaluationError(f"{type(exc).__name__}: {exc}") from exc
    return to_item(item, result)
