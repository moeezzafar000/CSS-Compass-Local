"""M10 admin user management (API-35, API-51). Lists reuse SafeUser, so no hashes or tokens."""

from typing import Literal

from pydantic import BaseModel, ConfigDict


class UserStatusUpdate(BaseModel):
    """PATCH /admin/users/{id}/status. Only these two states can be set by an admin."""

    model_config = ConfigDict(extra="forbid")

    status: Literal["ACTIVE", "INACTIVE"]
