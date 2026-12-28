"""M13 lectures: API-24 list and the one-lecture read behind the player screen."""

from typing import Any

from bson import ObjectId

from app.repositories import question_versions, resources, subjects, topics
from app.schemas.common import Page
from app.schemas.lectures import LectureCard, LectureQuery, LectureRelated
from app.schemas.recommendations import PracticeHint
from app.schemas.resources import ResourceCard
from app.services import content_common, youtube
from app.services.resource_cards import card_fields


def _names(documents: list[dict[str, Any]]) -> tuple[dict[Any, str], dict[Any, str]]:
    subject_ids = {document["subject_id"] for document in documents}
    topic_ids = {topic for document in documents for topic in document["topic_ids"]}
    subject_names = {row["_id"]: row["name"] for row in subjects.find_by_ids_ordered(subject_ids)}
    topic_names = {row["_id"]: row["name"] for row in topics.find_by_ids(topic_ids)}
    return subject_names, topic_names


def _card(
    document: dict[str, Any], subject_names: dict[Any, str], topic_names: dict[Any, str]
) -> LectureCard:
    return LectureCard(
        **card_fields(document),
        video_url=document["video_url"],
        youtube_video_id=youtube.video_id(document["video_url"]),
        channel=document.get("channel"),
        duration_min=document.get("duration_min"),
        subject_name=subject_names.get(document["subject_id"]),
        topic_names=[topic_names[t] for t in document["topic_ids"] if t in topic_names],
    )


def list_lectures(query: LectureQuery) -> Page[LectureCard]:
    """API-24: published lectures only. Drafts, rejected and withdrawn ones never appear."""
    subject_id = ObjectId(query.subject_id) if query.subject_id else None
    topic_id = ObjectId(query.topic_id) if query.topic_id else None
    skip = (query.page - 1) * query.page_size
    documents, total = resources.find_published_videos(subject_id, topic_id, skip, query.page_size)
    subject_names, topic_names = _names(documents)
    items = [_card(document, subject_names, topic_names) for document in documents]
    return Page(items=items, page=query.page, page_size=query.page_size, total=total)


def read_lecture(lecture_id: str) -> LectureCard:
    document = resources.find_published_video(content_common.parse_id(lecture_id))
    if document is None:
        raise content_common.not_found()
    return _card(document, *_names([document]))


MAX_RELATED_NOTES = 5


def related(lecture_id: str) -> LectureRelated:
    """FR-075: approved notes and practice that share this lecture's subject and topic tags.

    Notes are PUBLISHED NOTE resources of the same subject that share at least one topic,
    the most shared topics first (ties: id). Only tags are compared: no transcript, no
    recommendation service. Practice is the lecture's own subject and topics.
    """
    lecture = resources.find_published_video(content_common.parse_id(lecture_id))
    if lecture is None:
        raise content_common.not_found()
    lecture_topics = {str(topic) for topic in lecture["topic_ids"]}
    candidates = [
        document
        for document in resources.find_published_by_topics(lecture["topic_ids"])
        if document["type"] == "NOTE" and document["subject_id"] == lecture["subject_id"]
    ]

    def shared(document: dict[str, Any]) -> int:
        return len(lecture_topics & {str(topic) for topic in document["topic_ids"]})

    candidates.sort(key=lambda document: (-shared(document), str(document["_id"])))
    notes = [ResourceCard(**card_fields(document)) for document in candidates[:MAX_RELATED_NOTES]]
    topic_ids = list(lecture["topic_ids"])
    practice = PracticeHint(
        subject_id=str(lecture["subject_id"]), topic_ids=[str(topic) for topic in topic_ids]
    )
    count = len(question_versions.find_published_ids(lecture["subject_id"], topic_ids))
    return LectureRelated(
        notes=notes, practice=practice if topic_ids else None, practice_questions=count
    )
