"""M08 route: API-25 POST /assistant/guidance (retrieved guidance, no generation)."""

from fastapi import APIRouter

from app.api.deps import StudentUser
from app.schemas.assistant import GuidanceRequest
from app.services import assistant

router = APIRouter(prefix="/assistant", tags=["assistant"])


def _citation(citation):
    return citation.model_dump(include={"title", "resource_id", "field"})


@router.post("/guidance")
def ask_for_guidance(body: GuidanceRequest, auth: StudentUser) -> dict:
    result = assistant.guidance(body, auth.user_id)
    data = result.model_dump(include={"status", "mode", "topic", "output_label", "guidance"})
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
    if result.status == "OK" and result.mode == "EXPLAIN" and result.passages:
        # Extract the leading substantive sentence, keeping its exact source.
        import re
        excerpt = result.passages[0].excerpt
        sentences = [line.strip() for line in re.split(r"(?<=[.!?])\s+|\n", excerpt)
                     if not line.lstrip().startswith("#") and len(line.split()) >= 6]
        words = set(re.findall(r"\w{4,}", body.query.lower())) - {"what", "when", "which", "explain"}
        if sentences:
            def relevance(sentence):
                terms = set(re.findall(r"\w{4,}", sentence.lower()))
                intent = bool(words & {"demand", "demands", "demanded", "requested"}) and bool(
                    terms & {"asked", "demanded", "proposed", "sought", "requested", "required", "urged"} or
                    (words & {"demand", "demands", "demanded"} and "called for" in sentence.lower()))
                return 3 * int(intent) + len(words & terms)
            data["lead"] = max(sentences, key=relevance)
    return data
