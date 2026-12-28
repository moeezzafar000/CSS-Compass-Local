"""M03 practice and quiz routes: API-14, 15, 16, 17 and API-40."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, StudentUser
from app.schemas.attempts import (
    AttemptDetail,
    AttemptHistoryQuery,
    AttemptStart,
    AttemptStarted,
    AttemptSubmitted,
    AttemptSummary,
    ResponseSave,
    ResponseSaved,
)
from app.schemas.common import Page
from app.services import attempts

router = APIRouter(tags=["attempts"])


@router.post("/attempts", status_code=201)
def start_attempt(body: AttemptStart, auth: StudentUser) -> AttemptStarted:
    return attempts.start_attempt(body, auth.user_id)


@router.get("/attempts/{attempt_id}")
def read_attempt(attempt_id: str, auth: CurrentUser) -> AttemptDetail:
    return attempts.read_attempt(attempt_id, auth.user_id)


@router.put("/attempts/{attempt_id}/responses/{question_id}")
def save_response(
    attempt_id: str, question_id: str, body: ResponseSave, auth: CurrentUser
) -> ResponseSaved:
    return attempts.save_response(attempt_id, question_id, body, auth.user_id)


@router.post("/attempts/{attempt_id}/submit", status_code=202)
def submit_attempt(attempt_id: str, auth: CurrentUser) -> AttemptSubmitted:
    return attempts.submit_attempt(attempt_id, auth.user_id)


@router.get("/me/attempts")
def list_my_attempts(
    query: Annotated[AttemptHistoryQuery, Query()], auth: CurrentUser
) -> Page[AttemptSummary]:
    return attempts.list_attempts(query, auth.user_id)
