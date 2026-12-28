"""M06 routes: API-31 POST /admin/questions/generate, and the template list for its form.

Registered before `admin_questions` so `/templates` is not read as a question id.
"""

from fastapi import APIRouter

from app.api.deps import AdminUser
from app.schemas.question_drafts import DraftCreated, DraftRequest, TemplateOut
from app.services import question_drafts

router = APIRouter(prefix="/admin/questions", tags=["admin"])


@router.get("/templates")
def list_templates(auth: AdminUser) -> list[TemplateOut]:
    return question_drafts.list_templates()


@router.post("/generate", status_code=201)
def generate_draft(body: DraftRequest, auth: AdminUser) -> DraftCreated:
    return question_drafts.generate(body)
