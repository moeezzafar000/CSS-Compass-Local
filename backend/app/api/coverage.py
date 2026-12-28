from fastapi import APIRouter

from app.api.deps import StudentUser
from app.services.coverage import inventory

router = APIRouter(tags=["study"])


@router.get("/practice/inventory")
def practice_inventory(auth: StudentUser) -> dict:
    return inventory()
