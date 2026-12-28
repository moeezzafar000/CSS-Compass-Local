"""M04 with M05: "Review this concept" (decision D40).

A key point that the M05 checker did not detect in a student's written answer becomes a separate
suggestion on Study next, with the published notes that the rubric links to that point. It sits
beside the topic suggestions of rule M04-R1 and never changes them: it is not a mark, it is not
counted in s or in the resource rank (M04 decision D3), and a point the checker did not detect is
not treated as a wrong exam answer.

The rule:

1. Evidence is the student's marked attempts (COMPLETED / COMPLETED_PARTIAL) at their latest
   evaluation revision, after the same filters as API-20 (subject, question type, from, to).
2. For each written question only the **latest** answer counts (the same rule as BR-09 for
   marks): a retry that now covers the point removes the suggestion. If the latest answer has no
   concept feedback (the model was off or failed, or the answer was a keyword list), it gives no
   suggestion, and an older answer does not stand in for it.
3. Each concept of that answer with status `not_detected` is one suggestion. `uncertain` is not:
   a related passage was found.
4. Its notes are the concept's `resource_ids` in the rubric copy frozen with the attempt, kept
   only while PUBLISHED now (FR-030): a note withdrawn since is not linked, a note published
   since is. No published note gives `no_resource_available`.
5. Newest answer first, then the rubric's order of concepts; at most MAX_CONCEPT_REVIEWS.

It reads only; it never writes and never invents a score.
"""

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from bson import ObjectId

from app.repositories import attempts, evaluations, resources, subjects
from app.schemas.recommendations import ConceptReview, ConceptReviewReason, ReviewResource
from app.schemas.rubrics import SEMANTIC_TYPES
from app.services import evidence
from app.services.resource_cards import card_fields

MAX_CONCEPT_REVIEWS = 5
WRITTEN_METHOD = "SEMANTIC_FEEDBACK"
FEEDBACK_READY = "FEEDBACK_READY"
NOT_DETECTED = "not_detected"
MESSAGE = (
    "The checker did not detect this point in your latest answer to this question. This is "
    "advisory feedback on key points, not a mark, and it does not prove the point was missing."
)
# Snapshot fields read on top of the evidence ones.
_EXTRA_FIELDS = ("prompt", "rubric.concepts")


def _latest_written(
    marked: Iterable[dict[str, Any]],
    latest: dict[Any, dict[str, Any]],
    question_type: str | None,
) -> list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], int]]:
    """(attempt, snapshot, result item, revision) of the latest written answer per question."""
    by_question: dict[str, tuple[tuple[datetime, int], tuple]] = {}
    for attempt in marked:
        evaluation = latest[attempt["_id"]]
        revision = evaluation["revision"]
        snapshots = {str(s["question_id"]): s for s in attempt.get("snapshots", [])}
        for result in evaluation.get("result_items", []):
            if result.get("method") != WRITTEN_METHOD:
                continue
            question_id = str(result.get("question_id"))
            snapshot = snapshots.get(question_id)
            if snapshot is None or snapshot.get("type") not in SEMANTIC_TYPES:
                continue
            if question_type is not None and snapshot.get("type") != question_type:
                continue
            recency = (attempt["submitted_at"], revision)
            current = by_question.get(question_id)
            if current is None or recency > current[0]:
                by_question[question_id] = (recency, (attempt, snapshot, result, revision))
    ordered = sorted(by_question.items(), key=lambda kv: (kv[1][0], kv[0]), reverse=True)
    return [entry for _, (_, entry) in ordered]


def _frozen_links(snapshot: dict[str, Any]) -> dict[str, list[ObjectId]]:
    rubric = snapshot.get("rubric") or {}
    links: dict[str, list[ObjectId]] = {}
    for concept in rubric.get("concepts") or []:
        links[str(concept.get("id"))] = [
            r if isinstance(r, ObjectId) else ObjectId(str(r))
            for r in concept.get("resource_ids") or []
            if ObjectId.is_valid(str(r))
        ]
    return links


def _missed(
    entries: list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], int]],
) -> list[tuple[dict[str, Any], dict[str, Any], dict[str, Any], int, dict[str, Any], list]]:
    found = []
    for attempt, snapshot, result, revision in entries:
        if result.get("item_status") != FEEDBACK_READY:
            continue
        links = _frozen_links(snapshot)
        for concept in result.get("concepts") or []:
            if concept.get("status") == NOT_DETECTED:
                ids = links.get(str(concept.get("id")), [])
                found.append((attempt, snapshot, result, revision, concept, ids))
                if len(found) == MAX_CONCEPT_REVIEWS:
                    return found
    return found


def for_user(
    user_id: ObjectId,
    subject_id: ObjectId | None = None,
    question_type: str | None = None,
    from_: datetime | None = None,
    to: datetime | None = None,
) -> list[ConceptReview]:
    """The student's "Review this concept" suggestions, newest answer first."""
    if question_type is not None and question_type not in SEMANTIC_TYPES:
        return []
    latest = evidence.latest_evaluations(evaluations.find_for_user(user_id))
    if not latest:
        return []
    marked = attempts.find_marked_for_user(
        user_id, latest.keys(), subject_id, from_, to, extra_fields=_EXTRA_FIELDS
    )
    missed = _missed(_latest_written(marked, latest, question_type))
    if not missed:
        return []
    wanted = {r for *_, ids in missed for r in ids}
    published = {d["_id"]: d for d in resources.find_published_by_ids(wanted)} if wanted else {}
    subject_ids = {attempt["subject_id"] for attempt, *_ in missed}
    names = {str(s["_id"]): s.get("name") for s in subjects.find_by_ids_ordered(subject_ids)}
    reviews = []
    for attempt, snapshot, _result, revision, concept, ids in missed:
        cards = [
            ReviewResource(**card_fields(published[r]), revision=published[r].get("revision"))
            for r in dict.fromkeys(ids)
            if r in published
        ]
        reviews.append(
            ConceptReview(
                reason=ConceptReviewReason.CONCEPT_NOT_DETECTED,
                message=MESSAGE,
                question_id=str(snapshot["question_id"]),
                question_prompt=snapshot.get("prompt"),
                subject_id=str(attempt["subject_id"]),
                subject_name=names.get(str(attempt["subject_id"])),
                topic_ids=[str(t) for t in snapshot.get("topic_ids") or []],
                concept_id=str(concept.get("id")),
                concept_description=concept.get("description"),
                attempt_id=str(attempt["_id"]),
                evaluation_revision=revision,
                answered_at=attempt["submitted_at"],
                resources=cards,
                no_resource_available=not cards,
            )
        )
    return reviews
