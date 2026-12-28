"""Registration, sessions, CSRF and role rules (M01)."""

import hashlib
import hmac
import secrets
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any
from urllib.parse import urlsplit

from bson import ObjectId

from app.config import get_settings
from app.errors import AppError
from app.repositories import audit_events, sessions, users
from app.schemas.auth import (
    ChangePasswordRequest,
    CsrfTokenResponse,
    LoginRequest,
    LoginResponse,
    RegisterRequest,
)
from app.schemas.user import Role, SafeUser, UserStatus
from app.services import passwords
from app.services.clock import utc_now
from app.services.rate_limit import SlidingWindowLimiter
from app.services.user_service import to_safe_user

ABSOLUTE_LIFETIME = timedelta(hours=8)
IDLE_LIFETIME = timedelta(minutes=30)
# last_seen is written at most this often, to avoid a write on every request.
TOUCH_INTERVAL = timedelta(minutes=1)
# Sensitive actions need a sign-in no older than this.
RECENT_LOGIN = timedelta(minutes=15)
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

login_limiter = SlidingWindowLimiter(limit=5, window_seconds=15 * 60)
# The SRS gives no registration limit; this value is our proposal.
register_limiter = SlidingWindowLimiter(limit=10, window_seconds=60 * 60)


@dataclass(frozen=True)
class AuthContext:
    """The signed-in caller. Other modules take user_id and role from here, never the client."""

    user: dict[str, Any]
    session_id: ObjectId
    session_created_at: datetime

    @property
    def user_id(self) -> ObjectId:
        return self.user["_id"]

    @property
    def role(self) -> Role:
        return Role(self.user["role"])


@dataclass(frozen=True)
class NewSession:
    token: str
    response: LoginResponse


def _digest(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _check_rate(limiter: SlidingWindowLimiter, key: object) -> None:
    retry_after = limiter.acquire(key)
    if retry_after is not None:
        raise AppError(
            429,
            "RATE_LIMITED",
            "Too many attempts. Try again later.",
            retryable=True,
            headers={"Retry-After": str(retry_after)},
        )


def _csrf_failed() -> AppError:
    return AppError(403, "CSRF_FAILED", "The request failed the CSRF check.")


def _inactive() -> AppError:
    return AppError(403, "ACCOUNT_INACTIVE", "This account is not active.")


def _unauthenticated() -> AppError:
    return AppError(401, "UNAUTHENTICATED", "Sign in to continue.")


def _origin_allowed(url: str) -> bool:
    parts = urlsplit(url)
    return f"{parts.scheme}://{parts.netloc}" in get_settings().allowed_origin_set


def check_public_origin(origin: str | None) -> None:
    """Register and login have no session yet; still refuse calls from a foreign site."""
    if origin is not None and not _origin_allowed(origin):
        raise _csrf_failed()


def register(data: RegisterRequest, client_ip: str) -> SafeUser:
    _check_rate(register_limiter, client_ip)
    now = utc_now()
    document = {
        "email_normalized": data.email,
        "password_hash": passwords.hash_password(data.password),
        "name": data.name,
        "role": Role.STUDENT.value,
        "reviewer_capability": False,
        "status": UserStatus.ACTIVE.value,
        "preferences": None,
        "created_at": now,
        "updated_at": now,
    }
    try:
        user = users.insert(document)
    except users.DuplicateEmailError as exc:
        raise AppError(409, "EMAIL_TAKEN", "An account with this email already exists.") from exc
    return to_safe_user(user)


def _verify_credentials(data: LoginRequest) -> dict[str, Any]:
    invalid = AppError(401, "INVALID_CREDENTIALS", "Email or password is incorrect.")
    user = users.find_by_email(data.email)
    if user is None:
        passwords.verify_against_dummy(data.password)
        raise invalid
    matches, new_hash = passwords.verify_password(data.password, user["password_hash"])
    if not matches:
        raise invalid
    if new_hash:
        users.update(user["_id"], {"password_hash": new_hash}, utc_now())
    return user


def login(data: LoginRequest, client_ip: str) -> NewSession:
    key = (data.email, client_ip)
    _check_rate(login_limiter, key)
    user = _verify_credentials(data)
    # The password was right, so this was not a failure.
    login_limiter.reset(key)
    if user["status"] != UserStatus.ACTIVE:
        raise _inactive()
    return _start_session(user)


def _start_session(user: dict[str, Any]) -> NewSession:
    token, csrf_token = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
    now = utc_now()
    expires_at = now + ABSOLUTE_LIFETIME
    sessions.insert(
        {
            "token_hash": _digest(token),
            "user_id": user["_id"],
            "csrf_token_hash": _digest(csrf_token),
            "created_at": now,
            "last_seen": now,
            "expires_at": expires_at,
            "revoked_at": None,
        }
    )
    response = LoginResponse(user=to_safe_user(user), csrf_token=csrf_token, expires_at=expires_at)
    return NewSession(token=token, response=response)


def _live_session(token: str | None, now: datetime) -> dict[str, Any]:
    session = sessions.find_by_token_hash(_digest(token)) if token else None
    if session is None or session.get("revoked_at") is not None:
        raise _unauthenticated()
    if now >= session["expires_at"] or now - session["last_seen"] >= IDLE_LIFETIME:
        raise AppError(401, "SESSION_EXPIRED", "Your session has expired. Sign in again.")
    return session


def authenticate(
    token: str | None,
    method: str,
    csrf_token: str | None,
    origin: str | None,
    referer: str | None,
) -> AuthContext:
    """Run on every signed-in request: session, expiry, account status, then CSRF."""
    now = utc_now()
    session = _live_session(token, now)
    user = users.find_by_id(session["user_id"])
    if user is None:
        raise _unauthenticated()
    if user["status"] != UserStatus.ACTIVE:
        raise _inactive()
    if method not in SAFE_METHODS:
        source = origin or referer
        if not source or not _origin_allowed(source) or not csrf_token:
            raise _csrf_failed()
        if not hmac.compare_digest(_digest(csrf_token), session["csrf_token_hash"]):
            raise _csrf_failed()
    if now - session["last_seen"] >= TOUCH_INTERVAL:
        sessions.touch(session["_id"], user["_id"], now)
    return AuthContext(
        user=user, session_id=session["_id"], session_created_at=session["created_at"]
    )


def _recent_login_required(message: str) -> AppError:
    return AppError(403, "RECENT_LOGIN_REQUIRED", message)


def _check_password(auth: AuthContext, password: str, client_ip: str, wrong: AppError) -> None:
    """Re-check the caller's password. Shares the login budget, so it cannot guess faster."""
    key = (auth.user["email_normalized"], client_ip)
    _check_rate(login_limiter, key)
    matches, _ = passwords.verify_password(password, auth.user["password_hash"])
    if not matches:
        raise wrong
    login_limiter.reset(key)


def confirm_recent_login(auth: AuthContext, password: str, client_ip: str) -> None:
    """Gate for sensitive actions: a fresh session and the password again."""
    if utc_now() - auth.session_created_at > RECENT_LOGIN:
        raise _recent_login_required("Sign in again to continue.")
    _check_password(auth, password, client_ip, _recent_login_required("Password is incorrect."))


def change_password(auth: AuthContext, data: ChangePasswordRequest, client_ip: str) -> NewSession:
    """API-55. Signs out every session, then starts a fresh one for the caller."""
    wrong = AppError(403, "CURRENT_PASSWORD_INCORRECT", "Current password is incorrect.")
    _check_password(auth, data.current_password, client_ip, wrong)
    now = utc_now()
    new_hash = passwords.hash_password(data.new_password)
    # No transactions: the guarded write lets only one of two parallel changes through.
    user = users.set_password_hash_if(auth.user_id, auth.user["password_hash"], new_hash, now)
    if user is None:
        raise AppError(409, "CONFLICT", "The password was changed meanwhile. Sign in again.")
    sessions.revoke_all(auth.user_id, now)
    audit_events.insert(
        {
            "actor_id": auth.user_id,
            "action": "PASSWORD_CHANGED",
            "entity_type": "USER",
            "entity_id": auth.user_id,
            "revision": None,
            "reason": None,
            "at": now,
        }
    )
    return _start_session(user)


def reissue_csrf_token(auth: AuthContext) -> CsrfTokenResponse:
    """A fresh CSRF token for the caller's session, e.g. after a page reload lost the old one.

    Only the digest is stored, so the old token cannot be returned; it is replaced instead.
    Another open tab then gets CSRF_FAILED once and must call this again (the frontend
    client does that automatically). The response is unreadable cross-site: no CORS.
    """
    csrf_token = secrets.token_urlsafe(32)
    if not sessions.set_csrf_hash(auth.session_id, auth.user_id, _digest(csrf_token)):
        raise _unauthenticated()
    return CsrfTokenResponse(csrf_token=csrf_token)


def logout(auth: AuthContext) -> None:
    sessions.revoke(auth.session_id, auth.user_id, utc_now())


def ensure_role(auth: AuthContext, role: Role) -> None:
    if auth.role != role:
        raise AppError(403, "FORBIDDEN", "You do not have access to this.")


def ensure_reviewer(auth: AuthContext) -> None:
    ensure_role(auth, Role.ADMIN)
    if not auth.user["reviewer_capability"]:
        raise AppError(403, "FORBIDDEN", "Reviewer capability is required.")
