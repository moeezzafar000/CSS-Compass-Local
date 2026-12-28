"""M04 learning routes: API-20 GET /me/recommendations; M12 FR-070 GET /me/next-action."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser, StudentUser
from app.api.paging import PageNumber, PageSize
from app.schemas.recommendations import (
    NextActionOut,
    RecommendationQuery,
    RecommendationRecord,
    RecommendationsOut,
    RecordPage,
)
from app.services import next_action, recommendation_records

router = APIRouter(prefix="/me", tags=["learning"])


_item_private = {"smoothed_score": True, "s_rank": True, "resources": {"__all__": {"rank", "inputs"}}}
_hidden = {"rule_version": True, "schema_version": True, "items": {"__all__": _item_private},
           "concept_reviews": {"__all__": {"concept_id": True, "concept_description": True,
              "resources": {"__all__": {"rank", "inputs"}}}}}


@router.get("/recommendations", response_model_exclude=_hidden)
def read_recommendations(
    query: Annotated[RecommendationQuery, Query()], auth: CurrentUser
) -> RecommendationsOut:
    return recommendation_records.recommend(auth.user_id, query)


@router.get("/recommendations/records", response_model_exclude={"items": {"__all__": {"rule_version"}}})
def read_recommendation_records(
    auth: CurrentUser, page: PageNumber = 1, page_size: PageSize = 20
) -> RecordPage:
    """A1.19: the student's stored recommendation records, newest first."""
    return recommendation_records.list_records(auth.user_id, page, page_size)


@router.get("/recommendations/records/{record_id}", response_model_exclude=_hidden)
def read_recommendation_record(record_id: str, auth: CurrentUser) -> RecommendationRecord:
    """A1.19: why a recommendation was made, as it was made. Owner only."""
    return recommendation_records.read_record(auth.user_id, record_id)


@router.get("/next-action", response_model_exclude={"rule_version": True, "item": _item_private, "alternative": _item_private})
def read_next_action(auth: StudentUser) -> NextActionOut:
    return next_action.build(auth.user_id)
