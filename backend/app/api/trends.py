"""M06 routes: API-22 GET /topics/trends."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentUser
from app.schemas.trends import TrendQuery, TrendsOut
from app.services import trends

router = APIRouter(prefix="/topics", tags=["trends"])


@router.get("/trends")
def read_trends(query: Annotated[TrendQuery, Query()], auth: CurrentUser) -> TrendsOut:
    return trends.build(query)
