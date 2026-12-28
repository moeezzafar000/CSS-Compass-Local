from fastapi import APIRouter, Request, Response

from app.api.auth import set_session_cookie
from app.api.deps import SESSION_COOKIE, ClientIp, CurrentUser, StudentUser
from app.schemas.activity import ActivityCreate, ActivityOut
from app.schemas.auth import ChangePasswordRequest, LoginResponse
from app.schemas.subject_progress import SubjectProgressOut
from app.schemas.user import DeleteAccountRequest, DeletionRequestResponse, MeResponse, MeUpdate
from app.services import (
    account_deletion_service,
    activity_service,
    auth_service,
    subject_progress,
    user_service,
)

router = APIRouter(prefix="/me", tags=["me"])


@router.get("")
def read_me(auth: CurrentUser) -> MeResponse:
    return user_service.to_me(auth.user)


@router.patch("")
def update_me(body: MeUpdate, auth: CurrentUser) -> MeResponse:
    return user_service.update_me(auth.user_id, body)


@router.delete("", status_code=202)
def delete_me(
    body: DeleteAccountRequest, auth: CurrentUser, ip: ClientIp, response: Response
) -> DeletionRequestResponse:
    result = account_deletion_service.request_deletion(auth, body, ip)
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="lax")
    return result


@router.post("/activity", status_code=201)
def record_activity(body: ActivityCreate, auth: CurrentUser) -> ActivityOut:
    return activity_service.record(body, auth.user_id)


@router.get("/subject-progress")
def read_subject_progress(auth: StudentUser) -> SubjectProgressOut:
    return subject_progress.build(auth.user_id)


@router.post("/password")
def change_password(
    body: ChangePasswordRequest,
    auth: CurrentUser,
    ip: ClientIp,
    request: Request,
    response: Response,
) -> LoginResponse:
    session = auth_service.change_password(auth, body, ip)
    return set_session_cookie(session, request, response)
