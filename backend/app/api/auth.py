from fastapi import APIRouter, Depends, Request, Response

from app.api.deps import SESSION_COOKIE, ClientIp, CurrentUser, public_origin
from app.schemas.auth import CsrfTokenResponse, LoginRequest, LoginResponse, RegisterRequest
from app.schemas.user import SafeUser
from app.services import auth_service

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", status_code=201, dependencies=[Depends(public_origin)])
def register(body: RegisterRequest, ip: ClientIp) -> SafeUser:
    return auth_service.register(body, ip)


@router.post("/login", dependencies=[Depends(public_origin)])
def login(body: LoginRequest, ip: ClientIp, request: Request, response: Response) -> LoginResponse:
    session = auth_service.login(body, ip)
    return set_session_cookie(session, request, response)


def set_session_cookie(
    session: auth_service.NewSession, request: Request, response: Response
) -> LoginResponse:
    """Shared by login and change password (API-55): both start a new session."""
    response.set_cookie(
        SESSION_COOKIE,
        session.token,
        max_age=int(auth_service.ABSOLUTE_LIFETIME.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=request.url.scheme == "https",
    )
    return session.response


@router.get("/csrf", dependencies=[Depends(public_origin)])
def csrf_token(auth: CurrentUser, response: Response) -> CsrfTokenResponse:
    response.headers["Cache-Control"] = "no-store"
    return auth_service.reissue_csrf_token(auth)


@router.post("/logout", status_code=204)
def logout(auth: CurrentUser, response: Response) -> None:
    auth_service.logout(auth)
    response.delete_cookie(SESSION_COOKIE, httponly=True, samesite="lax")
