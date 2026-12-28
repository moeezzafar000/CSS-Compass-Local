from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import users
from app.schemas.user import MeResponse, MeUpdate, Preferences, SafeUser
from app.services.clock import utc_now


def _safe_fields(user: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": str(user["_id"]),
        "email": user["email_normalized"],
        "name": user["name"],
        "role": user["role"],
        "status": user["status"],
        "reviewer_capability": user["reviewer_capability"],
        "created_at": user["created_at"],
    }


def to_safe_user(user: dict[str, Any]) -> SafeUser:
    return SafeUser(**_safe_fields(user))


def to_me(user: dict[str, Any]) -> MeResponse:
    preferences = Preferences(**(user.get("preferences") or {}))
    return MeResponse(**_safe_fields(user), preferences=preferences)


def update_me(user_id: ObjectId, data: MeUpdate) -> MeResponse:
    changes = data.model_dump(exclude_unset=True)
    user = users.update(user_id, changes, utc_now()) if changes else users.find_by_id(user_id)
    if user is None:
        raise AppError(401, "UNAUTHENTICATED", "Sign in to continue.")
    return to_me(user)
