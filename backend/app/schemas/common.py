from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, StringConstraints


class Page[T](BaseModel):
    """Every list response."""

    items: list[T]
    page: int
    page_size: int
    total: int


# A 24-character hex MongoDB id, as sent by clients.
ObjectIdStr = Annotated[str, StringConstraints(pattern=r"^[0-9a-fA-F]{24}$", to_lower=True)]


def _unique(values: list[str]) -> list[str]:
    if len(set(values)) != len(values):
        raise ValueError("must not repeat")
    return values


# Format check only: M02 owns topics, and M10 does not look them up yet.
TopicIds = Annotated[list[ObjectIdStr], Field(min_length=1, max_length=20), AfterValidator(_unique)]


class FieldIssue(BaseModel):
    path: str
    issue: str


class ErrorDetail(BaseModel):
    code: str
    message: str
    retryable: bool
    request_id: str
    fields: list[FieldIssue] | None = None


class ErrorBody(BaseModel):
    error: ErrorDetail
