"""M10 catalogue admin (FR-053, D54): create and rename subjects, topics and sources.

Codes are fixed once created (other records and seed files refer to them), so an edit can
change only names, order and source details. Nothing here deletes: subjects, topics and
sources are referenced by questions, materials, rubrics and attempts.
"""

from datetime import date
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, field_validator

from app.schemas.common import ObjectIdStr
from app.schemas.resources import SourceKind
from app.schemas.study import SubjectGroup

Code = Annotated[
    str, StringConstraints(strip_whitespace=True, pattern=r"^[A-Z0-9][A-Z0-9-]{0,19}$")
]
Name = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=300)]
Order = Annotated[int, Field(ge=1, le=999, strict=True)]


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SubjectCreate(_Strict):
    code: Code
    name: Name
    group: SubjectGroup
    display_order: Order


class SubjectUpdate(_Strict):
    name: Name | None = None
    display_order: Order | None = None


class TopicCreate(_Strict):
    subject_id: ObjectIdStr
    code: Code
    name: Name
    display_order: Order
    parent_id: ObjectIdStr | None = None


class TopicUpdate(_Strict):
    name: Name | None = None
    display_order: Order | None = None


def _url(value: str | None) -> str | None:
    if value is not None and not value.startswith(("https://", "http://")):
        raise ValueError("must start with https:// or http://")
    return value


class SourceCreate(_Strict):
    """BR-01: every source names its publisher, title, access date and permission basis."""

    publisher: Text
    title: Text
    source_kind: SourceKind
    access_date: date
    permission_basis: Text
    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None

    _check_url = field_validator("url")(_url)

    @field_validator("access_date")
    @classmethod
    def _not_future(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("must not be in the future")
        return value


class SourceUpdate(_Strict):
    publisher: Text | None = None
    title: Text | None = None
    permission_basis: Text | None = None
    url: Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)] | None = None

    _check_url = field_validator("url")(_url)


class CatalogueCreated(BaseModel):
    id: str


class SourceOut(BaseModel):
    id: str
    publisher: str
    title: str
    source_kind: str | None = None
    access_date: date | None = None
    permission_basis: str | None = None
    url: str | None = None
