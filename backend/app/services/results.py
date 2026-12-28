"""API-18: an owner's marked results, joined to the frozen questions and their answers."""

from typing import Any

from bson import ObjectId

from app.repositories import attempts, evaluations
from app.schemas.results import AttemptResults, ConceptResult, ResultItem
from app.services import content_common

MESSAGES = {
    "IN_PROGRESS": "This attempt is still open. Submit it to see results.",
    "SUBMITTED": "Your answers are submitted and waiting to be marked.",
    "EVALUATING": "Your answers are being marked.",
    "COMPLETED": "All answers are marked.",
    "COMPLETED_PARTIAL": "Some answers have no mark yet. Unmarked answers are not zeros.",
    "EVALUATION_FAILED": "Marking could not finish. No marks are shown rather than wrong ones.",
}
MARKED = ("COMPLETED", "COMPLETED_PARTIAL")


def _key_fields(snapshot: dict[str, Any]) -> dict[str, Any]:
    key = snapshot.get("key") or {}
    rubric = snapshot.get("rubric") or {}
    return {
        "correct_option_id": key.get("option_id"),
        "explanation": key.get("explanation") if snapshot.get("type") == "MCQ" else None,
        "accepted_answers": key.get("accepted_answers"),
        "tolerance": key.get("tolerance"),
        "model_answer": key.get("model_answer") or rubric.get("model_answer"),
    }


def _item(
    stored: dict[str, Any], snapshot: dict[str, Any] | None, response: dict[str, Any] | None
) -> ResultItem:
    snapshot, response = snapshot or {}, response or {}
    extra: dict[str, Any] = {}
    if snapshot:
        extra = {
            "prompt": snapshot.get("prompt"),
            "options": snapshot.get("options") if snapshot.get("type") == "MCQ" else None,
            **_key_fields(snapshot),
        }
    return ResultItem(
        question_id=str(stored["question_id"]),
        type=stored["type"],
        method=stored["method"],
        item_status=stored.get("item_status"),
        mark=stored.get("mark"),
        max_mark=stored.get("max_mark", snapshot.get("max_mark", 0)),
        coverage_index=stored.get("coverage_index"),
        rubric_version=stored.get("rubric_version"),
        index_status=stored.get("index_status", "NOT_APPLICABLE"),
        concepts=[ConceptResult.model_validate(c) for c in stored.get("concepts") or []],
        gaps=stored.get("gaps") or [],
        feedback=stored.get("feedback") or [],
        resource_links=stored.get("resource_links") or [],
        assessment=stored.get("assessment"),
        writing_check=stored.get("writing_check"),
        selected_option_id=response.get("selected_option_id"),
        answer_text=response.get("answer_text"),
        **extra,
    )


def _evaluation(attempt: dict[str, Any]) -> dict[str, Any] | None:
    # A committed result not yet mirrored is read from the attempt itself.
    if attempt.get("mirror_pending") and attempt.get("pending_evaluation"):
        return attempt["pending_evaluation"]
    return evaluations.find_latest(attempt["_id"], attempt["user_id"])


def read_results(attempt_id: str, user_id: ObjectId) -> AttemptResults:
    attempt = attempts.find_owned(content_common.parse_id(attempt_id), user_id)
    if attempt is None:
        raise content_common.not_found()
    status = attempt["status"]
    snapshots = attempt.get("snapshots") or []
    max_mark = attempt.get("max_mark", sum(s.get("max_mark", 0) for s in snapshots))
    evaluation = _evaluation(attempt) if status in MARKED else None
    items: list[ResultItem] = []
    if evaluation is not None:
        by_question = {s["question_id"]: s for s in snapshots}
        answers = {r.get("question_id"): r for r in attempt.get("responses") or []}
        items = [
            _item(r, by_question.get(r["question_id"]), answers.get(r["question_id"]))
            for r in evaluation.get("result_items") or []
        ]
    message = MESSAGES.get(status, "")
    if status == "COMPLETED" and items and all(i.mark is None for i in items):
        message = "Writing saved. No automatic mark is available."
    if status in MARKED and evaluation is None:
        message = "Results are not available for this attempt."
    return AttemptResults(
        attempt_id=str(attempt["_id"]),
        status=status,
        evaluation_revision=evaluation["revision"] if evaluation else 0,
        items=items,
        overall_mark=evaluation.get("overall_mark") if evaluation else None,
        max_mark=max_mark,
        message=message,
        submitted_at=attempt.get("submitted_at"),
        evaluated_at=evaluation.get("created_at") if evaluation else None,
    )
