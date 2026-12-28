"""API-38: platform usage counts, computed live from the collections (never stored totals)."""

from app.repositories import analytics
from app.schemas.analytics import (
    AdminAnalyticsOut,
    AdminAnalyticsQuery,
    DateRange,
    ResourceOpens,
    TopResource,
)
from app.schemas.content import ContentStatus
from app.services.analytics_metrics import day_bounds
from app.services.clock import utc_now

TOP_RESOURCES = 10


def build(query: AdminAnalyticsQuery) -> AdminAnalyticsOut:
    # Here, and only here, zero is a real answer: it is a count.
    start, end = day_bounds(query.from_, query.to)
    by_status = analytics.resource_status_counts()
    opens = analytics.resource_open_counts(start, end)
    return AdminAnalyticsOut(
        # Only the size of the id set leaves this function.
        active_users=len(analytics.active_user_ids(start, end)),
        attempts_started=analytics.count_attempts("started_at", start, end),
        attempts_submitted=analytics.count_attempts("submitted_at", start, end),
        evaluations_failed=analytics.count_attempts("started_at", start, end, "EVALUATION_FAILED"),
        content_by_status={status: by_status.get(status.value, 0) for status in ContentStatus},
        resource_opens=ResourceOpens(
            OPENED=opens.get("OPENED", 0), DOWNLOADED=opens.get("DOWNLOADED", 0)
        ),
        top_resources=[
            TopResource(resource_id=str(d["_id"]), title=d["title"], opens=d["opens"])
            for d in analytics.top_published_resources(start, end, TOP_RESOURCES)
        ],
        range=DateRange(from_=query.from_, to=query.to),
        generated_at=utc_now(),
    )
