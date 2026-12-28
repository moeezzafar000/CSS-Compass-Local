"""Only learner-safe fields cross this boundary, including for old evaluations."""
from fastapi import APIRouter, Response
from pydantic import BaseModel, ConfigDict, Field

from app.api.deps import CurrentUser, StudentUser
from app.services import results
from app.services.learner_view import present
from app.services.revision_preview import preview

router = APIRouter(tags=["results"])


@router.get("/attempts/{attempt_id}/results")
def read_results(attempt_id: str, auth: CurrentUser) -> dict:
    return present(results.read_results(attempt_id, auth.user_id))


class RevisionBody(BaseModel):
    model_config = ConfigDict(extra="forbid")
    draft: str = Field(min_length=1, max_length=20_000)


@router.post("/attempts/{attempt_id}/questions/{question_id}/preview")
def preview_revision(attempt_id: str, question_id: str, body: RevisionBody,
                     auth: StudentUser, response: Response) -> dict:
    response.headers["Cache-Control"] = "no-store"
    return preview(attempt_id, question_id, body.draft, auth.user_id)
