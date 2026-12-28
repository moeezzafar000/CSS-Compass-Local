from typing import Annotated

from fastapi import APIRouter
from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.api.deps import ReviewerUser, StudentUser
from app.services import student_reviews as service

router = APIRouter(tags=["answer reviews"])
Note = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=2000)]


class Revision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    revision: int = Field(ge=1, strict=True)


class Feedback(Revision):
    criterion: Note
    quote: Note
    feedback: Note
    next_step: Note


class Appeal(Revision):
    reason: Note
    revision_text: str = Field(default="", max_length=20000)


@router.get("/attempts/{attempt_id}/reviews")
def mine(attempt_id: str, auth: StudentUser) -> list[dict]:
    return service.mine(auth.user_id, attempt_id)


@router.post("/attempts/{attempt_id}/reviews/{question_id}", status_code=201)
def request(attempt_id: str, question_id: str, auth: StudentUser) -> dict:
    return service.request(auth.user_id, attempt_id, question_id)


@router.get("/answer-reviews")
def queue(auth: ReviewerUser) -> list[dict]:
    return service.queue(auth.user_id)


@router.post("/answer-reviews/{rid}/claim")
def claim(rid: str, data: Revision, auth: ReviewerUser) -> dict:
    return service.transition(rid, auth.user_id, data.revision, "Assigned")


@router.post("/answer-reviews/{rid}/release")
def release(rid: str, data: Feedback, auth: ReviewerUser) -> dict:
    return service.transition(
        rid, auth.user_id, data.revision, "Released", **data.model_dump(exclude={"revision"})
    )


@router.post("/answer-reviews/{rid}/appeal")
def appeal(rid: str, data: Appeal, auth: StudentUser) -> dict:
    return service.transition(
        rid,
        auth.user_id,
        data.revision,
        "Reopened",
        reason=data.reason,
        revision_text=data.revision_text.strip(),
    )
