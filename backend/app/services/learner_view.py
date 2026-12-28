"""Separate immutable assessment evidence from public coaching."""
from app.services.revision_prompts import TIPS
from app.services.claim_checks import ADVICE
from app.schemas.results import AttemptResults, ResultItem
from app.services.assessment_semantic import _published_links


def coaching(item: ResultItem) -> dict:
    answer = item.answer_text or ""
    references = [*item.resource_links, *(link for c in item.concepts for link in c.resource_links)]
    readings = list(_published_links({link.id for link in references}).values())
    notes = []
    revision = next((TIPS[c.description] for c in item.concepts
                     if c.status == "not_detected" and c.description in TIPS), None)
    messages = {gap.concept_id: gap.message for gap in item.gaps}
    # Only surface text from the student's own answer. Never return rubric wording.
    seen = set()
    for concept in item.concepts:
        start, end = concept.start, concept.end
        if concept.caution and concept.warning_start is not None:
            start, end = concept.warning_start, concept.warning_end
        if start is None or end is None or not 0 <= start < end <= len(answer):
            continue
        if concept.status not in ("detected", "uncertain"):
            continue
        quote = answer[start:end]
        suggestion = messages.get(concept.id, "")
        if concept.status == "detected":
            note = "This passage relates to the question. Explain how the evidence supports your conclusion."
        elif suggestion in ADVICE.values():
            note = suggestion
        elif concept.caution:
            note = "Check the claim against the reading. Make its date, direction and any exceptions clear."
        else:
            note = TIPS.get(concept.description, "Explain how this sentence answers the question. Add one specific example.")
        if (quote, note) not in seen:
            notes.append({"quote": quote, "start": start, "end": end, "advice": note,
                          "heading": "Check this claim" if concept.caution and suggestion != ADVICE["example_only"] else
                          "Develop this point" if concept.status == "uncertain" else "Relevant passage"})
            seen.add((quote, note))
    priority = list(ADVICE.values())
    def order(row):
        heading = ("Check this claim", "Relevant passage", "Develop this point").index(row["heading"])
        concrete = row["advice"] in priority and row["advice"] not in (
            ADVICE["mention_only"], ADVICE["missing_context"], ADVICE["builtin:negation"])
        return heading, not concrete, row["start"]
    notes.sort(key=order)
    unique = {}
    for row in notes:
        unique.setdefault(row["quote"], row)
    notes = list(unique.values())
    guidance = "State your argument, give one specific example and explain why it matters."
    if item.item_status == "GUIDANCE_ONLY":
        notes = []
        guidance = (item.assessment and item.assessment.guidance) or guidance
    elif item.item_status == "FEEDBACK_UNAVAILABLE":
        guidance = "Your answer is saved. Ask a reviewer for feedback or try another exercise."
    elif notes:
        guidance = notes[0]["advice"]
        if notes[0]["heading"] != "Check this claim" and revision:
            guidance = revision
    elif item.item_status == "FEEDBACK_READY":
        guidance = "I could not connect your answer to the question. Restate your position and support it with evidence. Consider explaining your approach more explicitly."
    return {"passages": notes, "next_step": guidance, "resource_links": readings}


def present(result: AttemptResults) -> dict:
    public = result.model_dump(include={"attempt_id", "status", "overall_mark", "max_mark",
                                         "message", "submitted_at", "evaluated_at"})
    items = []
    for item in result.items:
        row = item.model_dump(include={"question_id", "type", "item_status", "mark", "max_mark",
                                       "prompt", "options", "selected_option_id", "answer_text"})
        row.update(feedback=[], method="WRITTEN")
        if item.type == "MCQ":
            row.update(method="OBJECTIVE", correct_option_id=item.correct_option_id,
                       explanation=item.explanation)
        elif item.type == "SHORT":
            row.update(method="OBJECTIVE", feedback=["A reviewer can check another valid wording."] if item.item_status=="NEEDS_REVIEW" else [])
        else:
            row.update(coaching(item))
            if item.mark is not None and item.method in ("SEMANTIC_FEEDBACK", "PROMPT_ESTIMATE"):
                row["feedback"] = item.feedback
                if item.method == "PROMPT_ESTIMATE":
                    row["next_step"] = item.feedback[1] if len(item.feedback) > 1 else item.feedback[0]
            if item.writing_check:
                row["writing_check"] = item.writing_check.model_dump(include={
                    "kind": True, "word_count": True, "word_limit": True, "outline": True,
                    "checks": {"__all__": {"label", "value", "status", "detail"}}})
        items.append(row)
    public["items"] = items
    return public
