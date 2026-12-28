from fastapi import APIRouter

from app.api.deps import AdminUser
from app.schemas.content import ContentType, ReviewRequest, ReviewResponse
from app.services import content_workflow

router = APIRouter(prefix="/admin/content", tags=["admin"])


@router.post("/{content_type}/{item_id}/review")
def review_content(
    content_type: ContentType, item_id: str, body: ReviewRequest, auth: AdminUser
) -> ReviewResponse:
    return content_workflow.review(content_type, item_id, body, auth.user_id)
