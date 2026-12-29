"""M08 route: API-25 POST /assistant/guidance (retrieved guidance, no generation)."""

from fastapi import APIRouter

from app.api.deps import StudentUser
from app.schemas.assistant import CatalogueReading, GuidanceRequest
from app.schemas.common import ObjectIdStr
from app.services import assistant

router = APIRouter(prefix="/assistant", tags=["assistant"])


def _citation(citation):
    return citation.model_dump(include={"title", "resource_id", "field"})


@router.get("/readings", response_model=list[CatalogueReading])
def available_readings(topic_id: ObjectIdStr, auth: StudentUser) -> list[dict[str, str]]:
    return assistant.readings(topic_id)


@router.post("/guidance")
def ask_for_guidance(body: GuidanceRequest, auth: StudentUser) -> dict:
    result = assistant.guidance(body, auth.user_id)
    data = result.model_dump(include={"status", "mode", "topic", "output_label", "guidance"})
    if result.reading:
        data["reading"] = result.reading.model_dump()
    data["passages"] = [{**_citation(p), "excerpt": p.excerpt, "type": p.type}
                        for p in result.passages]
    data["citations"] = [_citation(c) for c in result.citations]
    data["suggestions"] = [
        {"title": s.title, "message": s.message,
         "resource": _citation(s.resource) if s.resource else None}
        for s in result.suggestions
    ]
    outline = result.outline
    data["outline"] = None
    if outline:
        data["outline"] = {"title": outline.title, "note": "Build your own argument using the cited evidence.",
            "sections": [{"heading": section.heading, "guidance": section.guidance,
                "points": [{"text": p.text, "citation": _citation(p.citation)}
                           for p in section.points]} for section in outline.sections]}
    if result.highlights:
        lead, *support = result.highlights
        data["lead"] = lead.text
        data["lead_citation"] = _citation(lead.citation)
        data["support"] = [
            {"text": point.text, "citation": _citation(point.citation)} for point in support
        ]
    return data
