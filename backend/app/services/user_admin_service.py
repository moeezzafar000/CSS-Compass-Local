"""M10 admin user management: list accounts (API-51), activate or deactivate (API-35)."""

from bson import ObjectId

from app.errors import AppError
from app.repositories import audit_events, sessions, users
from app.schemas.admin_users import UserStatusUpdate
from app.schemas.common import Page
from app.schemas.user import SafeUser, UserStatus
from app.services.clock import utc_now
from app.services.user_service import to_safe_user


def _not_found() -> AppError:
    return AppError(404, "NOT_FOUND", "The user was not found.")


def list_users(status: UserStatus | None, page: int, page_size: int, role: str | None=None,q: str="") -> Page[SafeUser]:
    documents, total = users.find_page(
        status.value if status else None, (page - 1) * page_size, page_size,role,q
    )
    items = [to_safe_user(document) for document in documents]
    return Page(items=items, page=page, page_size=page_size, total=total)


def set_status(user_id: str, data: UserStatusUpdate, actor_id: ObjectId) -> SafeUser:
    if not ObjectId.is_valid(user_id):
        raise _not_found()
    target_id = ObjectId(user_id)
    user = users.find_by_id(target_id)
    if user is None:
        raise _not_found()
    if target_id == actor_id:
        raise AppError(409, "CONFLICT", "You cannot change your own account status.")
    current = user["status"]
    if current == UserStatus.PENDING_DELETION:
        raise AppError(409, "CONFLICT", "This account is waiting to be deleted.")
    if current == data.status:
        return to_safe_user(user)
    now = utc_now()
    # Changing status first means the very next request of that user already fails.
    changed = users.set_status_if(target_id, current, data.status, now)
    if changed is None:
        raise AppError(409, "CONFLICT", "The account changed meanwhile. Reload and try again.")
    if data.status == UserStatus.INACTIVE:
        sessions.revoke_all(target_id, now)
    audit_events.insert(
        {
            "actor_id": actor_id,
            "action": "USER_ACTIVATED" if data.status == UserStatus.ACTIVE else "USER_DEACTIVATED",
            "entity_type": "USER",
            "entity_id": target_id,
            "revision": None,
            "reason": None,
            "at": now,
        }
    )
    return to_safe_user(changed)
