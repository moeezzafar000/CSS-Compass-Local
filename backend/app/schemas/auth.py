from datetime import datetime
from typing import Annotated

from email_validator import validate_email
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, ValidationInfo, field_validator

from app.schemas.user import Name, SafeUser


def _normalise_email(value: str) -> str:
    # Not pydantic's EmailStr: that rejects the reserved .test domain used by the seed accounts.
    # EmailNotValidError is a ValueError, so a bad address becomes a normal 422.
    result = validate_email(value.strip(), check_deliverability=False, test_environment=True)
    return result.normalized.lower()


Email = Annotated[str, Field(max_length=254), AfterValidator(_normalise_email)]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    password: str = Field(min_length=12, max_length=128)
    name: Name


class LoginRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    email: Email
    # No minimum of 12 here: a wrong password is a generic 401, not a policy hint.
    password: str = Field(min_length=1, max_length=128)


class ChangePasswordRequest(BaseModel):
    """POST /me/password (API-55). New-password rules match RegisterRequest."""

    model_config = ConfigDict(extra="forbid")

    # No minimum of 12 here, as in LoginRequest: a wrong guess is not a policy hint.
    current_password: str = Field(min_length=1, max_length=128)
    new_password: str = Field(min_length=12, max_length=128)

    @field_validator("new_password")
    @classmethod
    def _new_differs(cls, value: str, info: ValidationInfo) -> str:
        if value == info.data.get("current_password"):
            raise ValueError("must differ from the current password")
        return value


class LoginResponse(BaseModel):
    user: SafeUser
    csrf_token: str
    expires_at: datetime


class CsrfTokenResponse(BaseModel):
    csrf_token: str
