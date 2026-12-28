"""Auth dependencies. Every module protects its routes with these.

    @router.get("/me/things")
    def list_things(auth: CurrentUser): ...    # or StudentUser, AdminUser, ReviewerUser

For records a user owns, pass auth.user_id into the repository filter.
"""

from typing import Annotated

from fastapi import Cookie, Depends, Header, Request

from app.schemas.user import Role
from app.services import auth_service
from app.services.auth_service import AuthContext

SESSION_COOKIE = "session"


def client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


ClientIp = Annotated[str, Depends(client_ip)]


def public_origin(origin: Annotated[str | None, Header()] = None) -> None:
    auth_service.check_public_origin(origin)


def current_user(
    request: Request,
    session: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
    x_csrf_token: Annotated[str | None, Header()] = None,
    origin: Annotated[str | None, Header()] = None,
    referer: Annotated[str | None, Header()] = None,
) -> AuthContext:
    return auth_service.authenticate(session, request.method, x_csrf_token, origin, referer)


CurrentUser = Annotated[AuthContext, Depends(current_user)]


def require_student(auth: CurrentUser) -> AuthContext:
    auth_service.ensure_role(auth, Role.STUDENT)
    return auth


def require_admin(auth: CurrentUser) -> AuthContext:
    auth_service.ensure_role(auth, Role.ADMIN)
    return auth


def require_reviewer(auth: CurrentUser) -> AuthContext:
    auth_service.ensure_reviewer(auth)
    return auth


StudentUser = Annotated[AuthContext, Depends(require_student)]
AdminUser = Annotated[AuthContext, Depends(require_admin)]
ReviewerUser = Annotated[AuthContext, Depends(require_reviewer)]
