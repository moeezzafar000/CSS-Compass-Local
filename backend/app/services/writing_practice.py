"""M03 writing practice from past papers (D60): list practice questions for formative scoring.

Each is written in the project's own words from a reviewed summary of a past-paper question, and
labelled with the paper it is based on. It is not the paper's wording, it has no marking points,
and it is kept out of past-paper statistics. A student starts one through the ordinary attempt
route (API-14) with its `question_id`.
"""

from typing import Any

from bson import ObjectId

from app.repositories import question_versions, subjects
from app.schemas.common import Page
from app.schemas.writing_practice import WritingPracticeItem, WritingPracticeQuery

NOTICE = (
    "Written by the project (by an AI, not checked by a subject expert) from a summary of the "
    "paper's question; it is not the exact FPSC wording. AI practice marks estimate relevance and development."
)
_THIRD_PARTY = " (external archive, not confirmed by FPSC)"


def _label(row: dict[str, Any], subject_name: str) -> str:
    based = row["based_on"]
    text = f"Based on {subject_name} {based['year']}, Q{based['question_no']}"
    return text + (_THIRD_PARTY if based["paper_kind"] == "THIRD_PARTY" else "")


def list_questions(query: WritingPracticeQuery) -> Page[WritingPracticeItem]:
    subject_id = ObjectId(query.subject_id) if query.subject_id else None
    rows, total = question_versions.find_practice_page(
        subject_id, (query.page - 1) * query.page_size, query.page_size
    )
    names = {s["_id"]: s["name"] for s in subjects.find_all_ordered()}
    items = [
        WritingPracticeItem(
            question_id=str(row["question_id"]),
            subject_id=str(row["subject_id"]),
            prompt=row["prompt"],
            label=_label(row, names.get(row["subject_id"], row["based_on"]["subject_code"])),
            year=row["based_on"]["year"],
            question_no=row["based_on"]["question_no"],
            paper_url=row["based_on"]["paper_url"],
            paper_kind=row["based_on"]["paper_kind"],
            word_limit=row.get("word_limit"),
            notice=NOTICE,
        )
        for row in rows
    ]
    return Page(items=items, page=query.page, page_size=query.page_size, total=total)
