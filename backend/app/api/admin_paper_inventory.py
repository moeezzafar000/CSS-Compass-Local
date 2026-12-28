"""M06 paper inventory for admins (FR-031, D53)."""

from fastapi import APIRouter

from app.api.deps import AdminUser
from app.schemas.common import ObjectIdStr
from app.schemas.paper_inventory import PaperRecordIn, PaperRecordOut
from app.services import paper_inventory_service

router = APIRouter(prefix="/admin/paper-inventory", tags=["admin"])


@router.get("/{subject_id}")
def list_papers(auth: AdminUser, subject_id: ObjectIdStr) -> list[PaperRecordOut]:
    return paper_inventory_service.list_for_subject(subject_id)


@router.put("/{subject_id}/{year}")
def put_paper(
    body: PaperRecordIn, auth: AdminUser, year: int, subject_id: ObjectIdStr
) -> PaperRecordOut:
    return paper_inventory_service.put(subject_id, year, body, auth.user_id)


@router.delete("/{subject_id}/{year}", status_code=204)
def delete_paper(auth: AdminUser, year: int, subject_id: ObjectIdStr) -> None:
    paper_inventory_service.remove(subject_id, year)
