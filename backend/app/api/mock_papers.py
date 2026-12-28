"""T5 mock papers: paper preview, handing in Part I early, and the paper result."""

from fastapi import APIRouter

from app.api.deps import CurrentUser, StudentUser
from app.schemas.mock_papers import PaperPreview, PaperResults, SectionClosed
from app.services import attempts, mock_papers

router = APIRouter(tags=["mock papers"])


@router.get("/mock-papers/{subject_id}")
def preview_paper(subject_id: str, auth: StudentUser) -> PaperPreview:
    return mock_papers.read_preview(subject_id)


@router.post("/attempts/{attempt_id}/sections/{section_key}/close")
def close_section(attempt_id: str, section_key: str, auth: CurrentUser) -> SectionClosed:
    return attempts.close_section(attempt_id, section_key, auth.user_id)


@router.get("/attempts/{attempt_id}/paper-results")
def read_paper_results(attempt_id: str, auth: CurrentUser) -> PaperResults:
    return mock_papers.read_paper_results(attempt_id, auth.user_id)
