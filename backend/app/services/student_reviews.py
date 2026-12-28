"""Qualitative, versioned review. No changes to the original answer, evaluation or marks."""

from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import attempts
from app.repositories import student_reviews as repo
from app.services import content_common, results
from app.services.clock import utc_now

Row = dict[str, Any]


def _view(row: Row, *, reviewer: bool = False) -> Row:
    info = {k: row[k] for k in ("state", "created_at", "kind", "revision")}
    info["id"] = str(row["_id"])
    if reviewer and row["state"] == "WAITING":
        return info
    info.update(
        question_id=str(row["question_ids"][0]),
        history=row["history"] if reviewer else [
            {**{k: event[k] for k in ("action", "at", "quote", "feedback", "next_step",
                                      "reason", "revision_text") if k in event},
             **({"criterion": "Reviewer feedback"} if event.get("criterion") else {})}
            for event in row["history"]
        ],
    )
    if reviewer:
        info.update(
            criteria=row["criteria"],
            version=row["version"],
            rubric_version=row["rubric_version"],
            prompt=row["prompt"],
            answer=row["answer"],
            accepted=row["accepted"],
        )
    return info


def mine(user: ObjectId, attempt_id: str) -> list[Row]:
    return [_view(r) for r in repo.owned(user, content_common.parse_id(attempt_id))]


def queue(reviewer: ObjectId) -> list[Row]:
    return [_view(r, reviewer=True) for r in repo.queue(reviewer)]


def _conflict() -> AppError:
    return AppError(
        409, "REVIEW_CHANGED", "The review has changed. Refresh to see its current status."
    )


def request(user: ObjectId, attempt_id: str, question_id: str) -> Row:
    evaluation = results.read_results(attempt_id, user)
    item = next((i for i in evaluation.items if i.question_id == question_id), None)
    if (
        not item
        or item.type == "MCQ"
        or (item.mark is not None and item.type not in ("DESCRIPTIVE", "ANALYTICAL", "COMPREHENSION"))
        or not (item.answer_text or "").strip()
    ):
        raise AppError(422, "INVALID_ANSWER", "Select a submitted written answer.")
    aid = content_common.parse_id(attempt_id)
    attempt = attempts.find_owned(aid, user)
    if not attempt:
        raise content_common.not_found()
    snap = next(s for s in attempt["snapshots"] if str(s["question_id"]) == question_id)
    rubric = snap.get("rubric") or {}
    criteria = [c["name"] for c in rubric.get("human_criteria") or []]
    criteria.extend(c["description"] for c in rubric.get("concepts") or [])
    if not criteria:
        criteria = {
            "ESSAY": ["Thesis and organisation", "Evidence and reasoning", "Language"],
            "PRECIS": ["Fidelity to original", "Concision and title", "Own wording"],
            "SHORT": ["Accepted variant or correction"],
        }.get(item.type, ["Relevance", "Evidence and reasoning"])
    now = utc_now()
    row = {
        "user_id": user,
        "attempt_id": aid,
        "question_ids": [snap["question_id"]],
        "active": True,
        "state": "WAITING",
        "created_at": now,
        "kind": item.type.value,
        "reviewer_id": None,
        "prompt": item.prompt,
        "answer": item.answer_text,
        "criteria": criteria,
        "accepted": item.accepted_answers,
        "version": snap.get("version", 1),
        "rubric_version": rubric.get("version"),
        "revision": 1,
        "history": [{"action": "Requested", "at": now}],
    }
    if not repo.create(row):
        raise _conflict()
    return _view(row)


def transition(rid: str, actor: ObjectId, revision: int, action: str, **fields: str) -> Row:
    oid = content_common.parse_id(rid)
    event = {"action": action, "at": utc_now(), **fields}
    if action == "Assigned":
        expected = {"state": "WAITING", "reviewer_id": None}
        changes = {"state": "ASSIGNED", "reviewer_id": actor}
    elif action == "Released":
        row = repo.assigned(oid, actor)
        if not row:
            raise content_common.not_found()
        if fields["criterion"] not in row["criteria"] or fields["quote"] not in row["answer"]:
            raise AppError(
                422, "INVALID_EVIDENCE", "Select a criterion and quote the answer exactly."
            )
        expected = {"state": "ASSIGNED", "reviewer_id": actor}
        changes = {"state": "RELEASED"}
    elif action == "Reopened":
        expected = {"state": "RELEASED", "user_id": actor}
        changes = {"state": "WAITING", "reviewer_id": None}
        if fields.get("revision_text"):
            changes["answer"] = fields["revision_text"]
    else:
        raise ValueError("Unsupported transition")
    updated = repo.change(oid, {**expected, "revision": revision}, changes, event)
    if not updated:
        raise _conflict()
    return _view(updated, reviewer=action != "Reopened")
