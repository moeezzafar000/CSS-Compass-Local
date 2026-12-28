"""Source names for the admin screens, so no one has to type a source id (D38)."""

from pydantic import BaseModel


class SourceName(BaseModel):
    id: str
    title: str
    publisher: str
