"""Read-only draft comparison. No attempt, answer, review, event or mark is saved."""
from bson import ObjectId

from app.errors import AppError
from app.repositories import attempts
from app.services import assessment_rules, content_common, results, writing_rules
from app.services.learner_view import coaching
from app.services.rate_limit import SlidingWindowLimiter

limiter = SlidingWindowLimiter(limit=20, window_seconds=3600)


def preview(attempt_id: str, question_id: str, draft: str, user_id: ObjectId) -> dict:
    attempt = attempts.find_owned(content_common.parse_id(attempt_id), user_id)
    if attempt is None or attempt["status"] not in results.MARKED:
        raise content_common.not_found()
    snap = next((s for s in attempt["snapshots"] if str(s["question_id"]) == question_id), None)
    if (not snap or snap["type"] not in writing_rules.SEMANTIC_TYPES or snap.get("practice_only")
            or snap.get("rubric_state") != "OK"):
        raise content_common.not_found()
    original = results.read_results(attempt_id, user_id)
    previous = next((i for i in original.items if i.question_id == question_id), None)
    if not previous or previous.item_status not in ("FEEDBACK_READY", "GUIDANCE_ONLY"):
        raise content_common.not_found()
    limit = min(600, writing_rules.effective_word_limit(snap["type"], snap.get("word_limit")) or 600)
    if not 1 <= writing_rules.count_words(draft) <= limit:
        raise AppError(422, "VALIDATION_FAILED", f"Write between 1 and {limit} words.")
    if draft.strip() == (previous.answer_text or "").strip():
        raise AppError(422, "VALIDATION_FAILED", "Edit the draft before comparing.")
    wait = limiter.acquire(user_id)
    if wait:
        raise AppError(429, "RATE_LIMITED", "You can compare 20 drafts per hour. Try again later.",
                       headers={"Retry-After": str(wait)}, retryable=True)
    response = {"answer_text": draft}
    stored = assessment_rules.grade_item(snap, response, final_try=True)
    if stored["item_status"] not in ("FEEDBACK_READY", "GUIDANCE_ONLY"):
        raise AppError(503, "MODEL_UNAVAILABLE", "Draft feedback is temporarily unavailable. Your original is safe.", retryable=True)
    current = results._item(stored, snap, response)
    before, after = coaching(previous), coaching(current)
    prior = {p["advice"] for p in before["passages"] if p["heading"] == "Check this claim"}
    now = {p["advice"] for p in after["passages"] if p["heading"] == "Check this claim"}
    if current.item_status == "GUIDANCE_ONLY":
        change = "There is too little evidence to compare these drafts."
    elif now - prior:
        change = "The new draft raises a different claim to check."
    elif now:
        change = "A claim still needs checking against the reading."
    elif prior and after["passages"]:
        change = "The earlier warning did not recur. Verify the revised claim against the reading."
    elif not after["passages"]:
        change = "The draft needs a clearer link to the question."
    elif before["next_step"] != after["next_step"]:
        change = "Your revision changed the suggested next step."
    else:
        change = "The main suggestion is unchanged. Try a specific example or ask for review."
    return {"change": change, "mark": current.mark, **after}
