"""API-41 (M01): record that the signed-in user opened or downloaded a published resource."""

from bson import ObjectId

from app.repositories import activity_events, resources
from app.schemas.activity import ActivityCreate, ActivityOut
from app.services import content_common
from app.services.clock import utc_now


def record(body: ActivityCreate, user_id: ObjectId) -> ActivityOut:
    """404 for an id that is not a PUBLISHED resource, so drafts and withdrawn items stay hidden."""
    resource_id = content_common.parse_id(body.resource_id)
    if resources.find_published(resource_id) is None:
        raise content_common.not_found()
    saved = activity_events.insert(user_id, resource_id, body.event.value, utc_now())
    return ActivityOut(
        id=str(saved["_id"]),
        resource_id=str(saved["resource_id"]),
        event=saved["event"],
        at=saved["at"],
    )
