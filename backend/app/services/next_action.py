"""M12 FR-070: the next recommended action and the data behind it.

This adds no rule of its own. It starts from the M04 recommendation (API-20) and keeps it
honest in one case: when the topic a student needs most has no published resource, API-20 quietly
skips it, so this names that topic, says plainly that it has no approved material, and offers the
first recommendation as an alternative. Each answer carries either a published resource or an
explicit no-resource state, and the practice link says how many published questions it draws from.
"""

from bson import ObjectId

from app.repositories import question_versions
from app.schemas.recommendations import (
    NextActionOut,
    NextActionState,
    PracticeHint,
    RecommendationItem,
    RecommendationQuery,
)
from app.services import recommendations

MESSAGE_NO_RESOURCE = "This topic has no approved study material yet."


def _practice_questions(hint: PracticeHint) -> int:
    topic_ids = [ObjectId(value) for value in hint.topic_ids]
    return len(question_versions.find_published_ids(ObjectId(hint.subject_id), topic_ids))


def _answer(
    state: NextActionState,
    message: str,
    cold_start: bool,
    item: RecommendationItem | None,
    alternative: RecommendationItem | None = None,
) -> NextActionOut:
    return NextActionOut(
        state=state,
        message=message,
        rule_version=recommendations.RULE_VERSION,
        cold_start=cold_start,
        item=item,
        alternative=alternative,
        practice_questions=_practice_questions(item.practice) if item else 0,
    )


def build(user_id: ObjectId) -> NextActionOut:
    """GET /me/next-action. Server-side only; the request carries nothing."""
    ranked = recommendations.build_for_user(user_id, RecommendationQuery())
    first = ranked.items[0] if ranked.items else None
    # A new student's starting suggestion already follows the syllabus order, so the check
    # below is for students with marks: their neediest topic must not be skipped in silence.
    if first is not None and ranked.cold_start:
        return _answer(NextActionState.RESOURCE, ranked.message, True, first)
    neediest = recommendations.neediest_topic(user_id)
    if neediest is None:
        if first is not None:
            return _answer(NextActionState.RESOURCE, ranked.message, ranked.cold_start, first)
        return _answer(NextActionState.NONE, ranked.message, ranked.cold_start, None)
    if first is not None and recommendations.has_published_resource(neediest.topic_id):
        return _answer(NextActionState.RESOURCE, ranked.message, ranked.cold_start, first)
    item = recommendations.name_items([recommendations.item_for(neediest, [])])[0]
    return _answer(NextActionState.NO_RESOURCE, MESSAGE_NO_RESOURCE, ranked.cold_start, item, first)
