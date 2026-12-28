"""M06 paper inventory (FR-031, D53): record a held paper's question count or a missing paper."""

from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import paper_inventory, subjects
from app.schemas.paper_inventory import MAX_YEAR, MIN_YEAR, PaperRecordIn, PaperRecordOut
from app.services.clock import utc_now


def _subject(subject_id: str) -> ObjectId:
    oid = ObjectId(subject_id)
    if subjects.find_by_id(oid) is None:
        raise AppError(404, "NOT_FOUND", "Subject not found.")
    return oid


def _year(year: int) -> int:
    if not MIN_YEAR <= year <= MAX_YEAR:
        raise AppError(404, "NOT_FOUND", "No paper for that year.")
    return year


def _out(document: dict[str, Any]) -> PaperRecordOut:
    return PaperRecordOut(
        subject_id=str(document["subject_id"]),
        year=document["year"],
        status=document["status"],
        expected_questions=document.get("expected_questions"),
        reason=document.get("reason"),
        updated_at=document["updated_at"],
    )


def put(subject_id: str, year: int, body: PaperRecordIn, user_id: ObjectId) -> PaperRecordOut:
    fields = body.model_dump(mode="json")
    stored = paper_inventory.upsert(_subject(subject_id), _year(year), fields, user_id, utc_now())
    return _out(stored)


def remove(subject_id: str, year: int) -> None:
    if not paper_inventory.delete(_subject(subject_id), _year(year)):
        raise AppError(404, "NOT_FOUND", "No inventory record for that paper.")


def list_for_subject(subject_id: str) -> list[PaperRecordOut]:
    return [_out(d) for d in paper_inventory.find_for_subject(_subject(subject_id))]
