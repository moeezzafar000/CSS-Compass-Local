"""API-33 / API-34: queue a feed import and read its status. Also manual entry (the fallback).

The job runs after the response (FastAPI background task) and is safe to run twice: a repeated
canonical URL is stored once. A failed fetch keeps every published article as it was.
"""

import hashlib
import logging
from datetime import timedelta
from typing import Any

from bson import ObjectId

from app.config import get_settings
from app.errors import AppError
from app.repositories import articles, feed_jobs
from app.schemas.content import ContentStatus
from app.schemas.news import (
    ArticleCreate,
    ArticleState,
    FeedSource,
    JobAccepted,
    JobStatus,
    SyncRequest,
)
from app.services import content_common, news_categories, news_feed, news_sorting
from app.services.clock import utc_now

logger = logging.getLogger(__name__)
LEASE = timedelta(minutes=2)
ZERO_COUNTS = {"fetched": 0, "kept": 0, "duplicates": 0, "rejected": 0, "held": 0}


def source_id() -> ObjectId | None:
    """A stable id for the one configured feed (the same URL always gives the same id)."""
    url = get_settings().news_feed_url.strip()
    return ObjectId(hashlib.sha1(url.encode()).digest()[:12]) if url else None


def _require_source(requested: str | None) -> ObjectId:
    configured = source_id()
    if configured is None:
        raise AppError(
            503, "DEPENDENCY_UNAVAILABLE", "No news feed is configured. Add items by hand instead."
        )
    if requested is not None and ObjectId(requested) != configured:
        raise content_common.not_found()
    return configured


def queue(data: SyncRequest) -> JobAccepted:
    """API-33: 202 with a job id. One active job per source; a second request gets 409."""
    source = _require_source(data.source_id)
    now = utc_now()
    active = feed_jobs.find_active(source)
    if active is not None and active.get("lease_until") and active["lease_until"] < now:
        # A job that died mid-run must not block imports for ever.
        feed_jobs.finish(
            active["_id"],
            {
                "state": "FAILED",
                "finished_at": now,
                "last_error": "The import stopped unexpectedly.",
            },
        )
    job_id = feed_jobs.create_active(
        {
            "source_id": source,
            "state": "QUEUED",
            **ZERO_COUNTS,
            "last_error": None,
            "retry_count": 0,
            "created_at": now,
            "updated_at": now,
            "finished_at": None,
            "lease_until": now + LEASE,
        }
    )
    if job_id is None:
        raise AppError(409, "JOB_ALREADY_RUNNING", "An import is already running.", retryable=True)
    return JobAccepted(job_id=str(job_id))


def same_title(title_norm: str, exclude: ObjectId | None = None) -> ObjectId | None:
    """The older item with the same normalised headline (FR-037), kept as its own entry.

    Only the link decides that two items are the same one. A headline shared by two links,
    such as two publishers covering one story, is noted for the reviewer, never merged.
    A headline with no letters or digits matches nothing.
    """
    return articles.first_with_title(title_norm, exclude) if title_norm else None


def _classifier_note(done: news_sorting.Sorted) -> dict[str, Any] | None:
    """What the trained classifier said, or None when the keyword rules sorted the item (D39)."""
    if done.prediction is None:
        return None
    return {
        "version": done.classifier_version,
        "label": done.prediction.label,
        "confidence": round(done.prediction.confidence, 3),
    }


def _store(
    item: news_feed.FeedItem,
    done: news_sorting.Sorted,
    source: ObjectId,
    name: str,
    counts: dict[str, int],
) -> None:
    suggestion = done.suggestion
    now = utc_now()
    title_norm = news_feed.normalize_title(item.title)
    same_title_as = same_title(title_norm)
    flag = suggestion.flag
    if flag is None and same_title_as is not None:
        flag = "DUPLICATE_TITLE"  # same headline already stored: a reviewer decides
    document = {
        "canonical_url": item.url,
        "title": item.title,
        "title_norm": title_norm,
        "permitted_excerpt": item.excerpt,
        "admin_summary": None,
        "summary_author_id": None,
        "topic_ids": [],
        "categories": [suggestion.category.value] if suggestion.category else [],
        "relevance_score": suggestion.score,
        "matched_terms": suggestion.matched_terms,
        "dictionary_version": news_categories.DICTIONARY_VERSION,
        "classifier": _classifier_note(done),
        "review_flag": flag,
        "same_title_as": same_title_as,
        "origin": "RSS",
        "source_id": source,
        "source_name": name,
        "published_at": item.published_at,
        "fetched_at": now,
        "status": ContentStatus.DRAFT.value,
        "revision": 1,
        "created_at": now,
        "updated_at": now,
    }
    if articles.insert(document) is None:
        counts["duplicates"] += 1
        return
    counts["kept"] += 1
    if flag is not None:
        counts["held"] += 1


def run_job(job_id: str) -> None:
    """Background task. Never raises: the outcome is written to the job."""
    oid = ObjectId(job_id)
    now = utc_now()
    job = feed_jobs.start(oid, now, now + LEASE)
    if job is None:
        return
    counts = dict(ZERO_COUNTS)
    try:
        settings = get_settings()
        raw = news_feed.fetch(settings.news_feed_url.strip())
        items, rejected = news_feed.parse(raw)
        counts["fetched"], counts["rejected"] = len(items) + rejected, rejected
        # One batch, so the classifier's sentence model runs once per import.
        done = news_sorting.sort_items([f"{i.title}. {i.excerpt or ''}" for i in items])
        for item, result in zip(items, done, strict=True):
            _store(item, result, job["source_id"], settings.news_feed_name, counts)
        changes: dict[str, Any] = {"state": "DONE", "last_error": None}
    except news_feed.FeedError as error:
        changes = {"state": "FAILED", "last_error": str(error)}
    except Exception:
        logger.exception("News import failed (job %s)", job_id)
        changes = {"state": "FAILED", "last_error": "The import failed. Try again later."}
    feed_jobs.finish(oid, {**changes, **counts, "updated_at": utc_now(), "finished_at": utc_now()})


def _status(job: dict[str, Any]) -> JobStatus:
    success = feed_jobs.latest_success(job["source_id"])
    return JobStatus(
        id=str(job["_id"]),
        source_id=str(job["source_id"]),
        state=job["state"],
        fetched=job["fetched"],
        kept=job["kept"],
        duplicates=job["duplicates"],
        rejected=job["rejected"],
        held=job["held"],
        last_error=job["last_error"],
        updated_at=job["updated_at"],
        finished_at=job["finished_at"],
        last_success_at=success["finished_at"] if success else None,
    )


def read_job(job_id: str) -> JobStatus:
    """API-34."""
    job = feed_jobs.find_by_id(content_common.parse_id(job_id))
    if job is None:
        raise content_common.not_found()
    return _status(job)


def read_source() -> FeedSource:
    configured = source_id()
    if configured is None:
        return FeedSource(
            configured=False, source_id=None, name=None, last_success_at=None, last_job_id=None
        )
    success = feed_jobs.latest_success(configured)
    last = feed_jobs.latest(configured)
    return FeedSource(
        configured=True,
        source_id=str(configured),
        name=get_settings().news_feed_name,
        last_success_at=success["finished_at"] if success else None,
        last_job_id=str(last["_id"]) if last else None,
    )


def create_manual(data: ArticleCreate, author_id: ObjectId) -> ArticleState:
    """Manual entry: always a DRAFT written by an admin, labelled MANUAL."""
    url = news_feed.canonical_url(str(data.source_url))
    if url is None:
        raise AppError(422, "VALIDATION_FAILED", "The source link is not a public web address.")
    now = utc_now()
    published = (
        data.published_at
        if data.published_at.tzinfo
        else data.published_at.replace(tzinfo=now.tzinfo)
    )
    title_norm = news_feed.normalize_title(data.title)
    document = {
        "canonical_url": url,
        "title": data.title,
        "title_norm": title_norm,
        "permitted_excerpt": None,
        "admin_summary": data.summary,
        "summary_author_id": author_id,
        "topic_ids": [],
        "categories": [c.value for c in dict.fromkeys(data.categories)],
        "relevance_score": 0.0,
        "matched_terms": [],
        "dictionary_version": news_categories.DICTIONARY_VERSION,
        "review_flag": None,
        "same_title_as": same_title(title_norm),
        "origin": "MANUAL",
        "source_id": ObjectId(),
        "source_name": data.source_name,
        "published_at": published,
        "fetched_at": now,
        "status": ContentStatus.DRAFT.value,
        "revision": 1,
        "created_at": now,
        "updated_at": now,
    }
    inserted = articles.insert(document)
    if inserted is None:
        raise AppError(409, "DUPLICATE", "An item with this source link already exists.")
    return ArticleState(id=str(inserted), status=ContentStatus.DRAFT, revision=1)
