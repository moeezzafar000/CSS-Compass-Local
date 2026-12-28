"""M03 writing practice from past papers (D60): GET /practice/writing."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import StudentUser
from app.schemas.common import Page
from app.schemas.writing_practice import WritingPracticeItem, WritingPracticeQuery
from app.services import writing_practice

router = APIRouter(tags=["practice"])


@router.get("/practice/writing")
def list_writing_practice(
    query: Annotated[WritingPracticeQuery, Query()], auth: StudentUser
) -> Page[WritingPracticeItem]:
    return writing_practice.list_questions(query)
