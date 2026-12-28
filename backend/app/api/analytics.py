"""M12 analytics routes."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import AdminUser, StudentUser
from app.schemas.analytics import (
    AdminAnalyticsOut,
    AdminAnalyticsQuery,
    MyAnalyticsOut,
    MyAnalyticsQuery,
)
from app.services import admin_analytics
from app.services import analytics as student_analytics

router = APIRouter(tags=["analytics"])


@router.get("/me/analytics", response_model_exclude={
    "by_method": {"semantic": {"mean_coverage", "scale"}},
    "by_subject": {"__all__": {"by_method": {"semantic": {"mean_coverage", "scale"}}}},
    "over_time": {"__all__": {"config_note"}},
})
def read_my_analytics(
    query: Annotated[MyAnalyticsQuery, Query()], auth: StudentUser
) -> MyAnalyticsOut:
    return student_analytics.build_for_user(auth.user_id, query)


@router.get("/admin/analytics")
def read_platform_analytics(
    query: Annotated[AdminAnalyticsQuery, Query()], auth: AdminUser
) -> AdminAnalyticsOut:
    return admin_analytics.build(query)


@router.get("/me/overview")
def overview(auth: StudentUser) -> dict:
    from app.db import get_db

    db = get_db()
    owner = {"user_id": auth.user_id}
    pending = db.review_requests.count_documents({**owner, "active": True, "state": {"$in": ["WAITING", "ASSIGNED"]}})
    last = db.activity_events.find_one({**owner, "event": "OPENED"}, sort=[("at", -1)])
    resource = db.resources.find_one({"_id": last["resource_id"], "status": "PUBLISHED"}) if last else None
    total = 0
    for attempt in db.attempts.find({**owner, "status": {"$in": ["COMPLETED", "COMPLETED_PARTIAL", "EVALUATING", "SUBMITTED"]}}, {"responses": 1}):
        total += sum(1 for answer in attempt.get("responses", []) if
                     answer.get("selected_option_id") or (answer.get("answer_text") or "").strip())
    return {"answered": total, "pending": pending,
            "last": {"id": str(resource["_id"]), "title": resource["title"], "type": resource["type"]} if resource else None}


@router.get("/admin/overview")
def editorial_overview(auth: AdminUser) -> dict:
    from datetime import UTC, timedelta
    from app.db import get_db
    from app.repositories import analytics, worker_state
    from app.services.clock import utc_now

    db = get_db()
    now = utc_now()
    since = now - timedelta(days=30)
    ids = analytics.active_user_ids(since, now)
    heartbeat = worker_state.find_heartbeat()
    fresh = heartbeat and (now - heartbeat.replace(tzinfo=UTC)).total_seconds() < 45
    state = db.worker_state.find_one({"_id": "worker"}) or {}
    subjects = {s["_id"]:s["name"] for s in db.subjects.find()}
    pending = []
    changes = []
    total = 0
    for collection, kind, path in [(db.resources, "Material", "materials"), (db.question_versions, "Question", "questions"), (db.rubric_versions, "Rubric", "rubrics")]:
        total += collection.count_documents({"status":"PENDING_REVIEW"})
        for query, dest in [({"status":"PENDING_REVIEW"},pending),({}, changes)]:
            for doc in collection.find(query).sort("updated_at", -1).limit(6):
                dest.append({"title": (doc.get("title") or doc.get("prompt") or kind)[:90],
                             "kind":kind, "at":doc.get("updated_at") or doc.get("created_at"),
                             "subject":subjects.get(doc.get("subject_id")), "status":doc["status"],
                             "to":"/admin/"+path+"/"+str(doc["_id"])+("/edit" if path=="materials" else "")})
    def newest(rows):
        return sorted(rows,key=lambda d:str(d["at"] or ""),reverse=True)[:6]
    return {"pending":total,"queue":newest(pending),"changes":newest(changes),
            "students":db.users.count_documents({"_id":{"$in":list(ids)},"role":"STUDENT"}),
            "published":db.resources.count_documents({"status":"PUBLISHED"}),
            "worker":"Online" if fresh else "Waiting for heartbeat",
            "model":state.get("model","Starting") if fresh else "Unavailable",
            "search":state.get("search","Preparing") if fresh else "Unavailable",
            "indexed":len(db.resource_chunks.distinct("resource_id")),
            "unmapped":db.resources.count_documents({"type":"PAPER","status":"PUBLISHED","paper_tags.0":{"$exists":False}})}
