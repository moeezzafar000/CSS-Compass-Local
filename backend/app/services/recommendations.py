"""M04 recommendations: at most five next study resources, with the numbers behind each.

The rule is SRS Algorithm 5.4 as made precise in docs/modules/M04.md section 4. The per-topic
part (steps 1 to 5) lives in `services/evidence.py`, shared with M12; this module adds the
candidate set, the resource rank, the selection and the cold start. M04 never writes anything
and never invents a score: a topic without evidence has smoothed_score null, not 0.

Any change to a constant here or in evidence.py is a new RULE_VERSION (M04-R2), so a stored or
screenshotted result can always be reproduced.
"""

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from bson import ObjectId

from app.errors import AppError
from app.repositories import activity_events, question_versions, resources, subjects, topics
from app.schemas.recommendations import (
    EvidenceRef,
    Label,
    PracticeHint,
    RankedResource,
    RankInputs,
    Reason,
    RecommendationItem,
    RecommendationQuery,
    RecommendationsOut,
)
from app.services import concept_reviews, evidence
from app.services.evidence import (  # noqa: F401  (re-exported: the rule M04 is built on)
    DECIMALS,
    MIN_EVIDENCE,
    NEEDS_PRACTICE_BELOW,
    NEUTRAL,
    STRONG_FROM,
    WINDOW,
    ScoredItem,
    TopicIndicator,
    classify,
    normalize,
    retain_latest,
    smoothed_score,
)
from app.services.resource_cards import card_fields

RULE_VERSION = "M04-R1"
W_NEED, W_TYPE, W_UNOPENED = 0.6, 0.3, 0.1
MAX_RESOURCES = 5
MAX_PER_TOPIC = 2

RESOURCE_TYPES_FOR: dict[str, frozenset[str]] = {
    "MCQ": frozenset({"NOTE", "BOOK", "VIDEO"}),
    "SHORT": frozenset({"NOTE", "BOOK", "VIDEO"}),
    "DESCRIPTIVE": frozenset({"MODEL_ANSWER", "NOTE", "ARTICLE"}),
    "ANALYTICAL": frozenset({"MODEL_ANSWER", "NOTE", "ARTICLE"}),
    "COMPREHENSION": frozenset({"MODEL_ANSWER", "NOTE", "ARTICLE"}),
    "ESSAY": frozenset({"MODEL_ANSWER", "PAPER"}),
    "PRECIS": frozenset({"MODEL_ANSWER", "PAPER"}),
}
# Cold start: which resource type a beginner sees first.
COLD_START_TYPE_ORDER = ("NOTE", "MODEL_ANSWER", "PAPER", "BOOK", "VIDEO", "ARTICLE")

MESSAGE_RANKED = "Based on your latest marks on distinct questions."
MESSAGE_COLD_START = (
    "Starting suggestion: this follows syllabus order until objective or reviewer marks are available."
)
MESSAGE_EMPTY = "No study material is published for these topics yet."
MESSAGE_ALL_STRONG = "You are strong on every topic you have practised here. Try another topic."


@dataclass(frozen=True)
class Candidate:
    """A topic that may get resources: its indicator, focus question type and reason."""

    topic_id: str
    subject_id: str
    indicator: TopicIndicator
    focus_question_type: str | None
    reason: Reason


@dataclass(frozen=True)
class Ranked:
    """One resource ranked for the candidate topic that gives it the highest rank."""

    resource_id: str
    topic_id: str
    rank: float
    need: float
    type_match: int
    not_opened: int


# ---- pure rule (steps 6 to 9) ---------------------------------------------------


def rank(need: float, type_match: int, not_opened: int) -> float:
    """0.6 need + 0.3 type_match + 0.1 not_opened, rounded so float noise cannot break ties."""
    return round(W_NEED * need + W_TYPE * type_match + W_UNOPENED * not_opened, DECIMALS)


def focus_question_type(chosen: TopicIndicator, question_type: str | None) -> str | None:
    """The filter if given; else the type with the lowest mean x (ties: the most recent)."""
    if question_type is not None:
        return question_type
    by_type: dict[str, list[ScoredItem]] = {}
    for item in chosen.kept:
        by_type.setdefault(item.question_type, []).append(item)
    if not by_type:
        return None

    def key(entry: tuple[str, list[ScoredItem]]) -> tuple:
        kind, items = entry
        mean = round(sum(i.x for i in items) / len(items), DECIMALS)
        latest = max(i.submitted_at for i in items)
        return (mean, -latest.timestamp(), kind)

    return min(by_type.items(), key=key)[0]


def reason_for(label: Label | None, type_filtered: bool) -> Reason:
    if label in (Label.NEEDS_PRACTICE, Label.DEVELOPING):
        return Reason.TYPE_WEAKNESS if type_filtered else Reason.WEAK_TOPIC
    return Reason.NOT_PRACTISED


def candidates(
    topic_subjects: Mapping[str, str],
    indicators: Mapping[str, Sequence[TopicIndicator]],
    question_type: str | None,
) -> dict[str, Candidate]:
    """Every topic in scope except STRONG ones (D1). An untried topic gets s_rank 0.5."""
    result: dict[str, Candidate] = {}
    for topic_id, subject_id in topic_subjects.items():
        groups = indicators.get(topic_id)
        chosen = evidence.choose_indicator(groups) if groups else evidence.untried(topic_id)
        if chosen.label == Label.STRONG:
            continue
        focus = focus_question_type(chosen, question_type)
        reason = reason_for(chosen.label, question_type is not None)
        result[topic_id] = Candidate(topic_id, subject_id, chosen, focus, reason)
    return result


def rank_resources(
    documents: Iterable[Mapping[str, Any]],
    topic_candidates: Mapping[str, Candidate],
    opened: set[str],
) -> list[Ranked]:
    """Rank each resource for its best candidate topic (ties: lower topic_id); keep it once."""
    ranked: list[Ranked] = []
    for document in documents:
        resource_id = str(document["_id"])
        not_opened = 0 if resource_id in opened else 1
        best: Ranked | None = None
        for topic_id in sorted({str(t) for t in document["topic_ids"]}):
            candidate = topic_candidates.get(topic_id)
            if candidate is None:
                continue
            need = 1 - candidate.indicator.s_rank
            matching = RESOURCE_TYPES_FOR.get(candidate.focus_question_type or "", frozenset())
            type_match = 1 if document["type"] in matching else 0
            value = rank(need, type_match, not_opened)
            if best is None or value > best.rank:
                best = Ranked(resource_id, topic_id, value, need, type_match, not_opened)
        if best is not None:
            ranked.append(best)
    return ranked


def select(ranked: Iterable[Ranked]) -> list[Ranked]:
    """Highest rank first (ties: resource id); at most 2 per topic and 5 in total."""
    taken: list[Ranked] = []
    per_topic: dict[str, int] = {}
    for entry in sorted(ranked, key=lambda r: (-r.rank, r.resource_id)):
        if per_topic.get(entry.topic_id, 0) >= MAX_PER_TOPIC:
            continue
        taken.append(entry)
        per_topic[entry.topic_id] = per_topic.get(entry.topic_id, 0) + 1
        if len(taken) == MAX_RESOURCES:
            break
    return taken


def cold_start_select(
    ordered_topic_ids: Sequence[str], documents: Iterable[Mapping[str, Any]], opened: set[str]
) -> list[tuple[str, str]]:
    """(topic_id, resource_id) pairs in syllabus order: up to 2 per topic, 5 in total."""
    by_topic: dict[str, list[Mapping[str, Any]]] = {}
    for document in documents:
        for topic_id in {str(t) for t in document["topic_ids"]}:
            by_topic.setdefault(topic_id, []).append(document)

    def key(document: Mapping[str, Any]) -> tuple:
        resource_id = str(document["_id"])
        kind = document["type"]
        priority = COLD_START_TYPE_ORDER.index(kind) if kind in COLD_START_TYPE_ORDER else 99
        return (resource_id in opened, priority, resource_id)

    picked: list[tuple[str, str]] = []
    used: set[str] = set()
    for topic_id in ordered_topic_ids:
        fresh = [d for d in by_topic.get(topic_id, []) if str(d["_id"]) not in used]
        for document in sorted(fresh, key=key)[:MAX_PER_TOPIC]:
            picked.append((topic_id, str(document["_id"])))
            used.add(str(document["_id"]))
            if len(picked) == MAX_RESOURCES:
                return picked
    return picked


# ---- orchestration ---------------------------------------------------------------


def _round(value: float | None) -> float | None:
    return None if value is None else round(value, DECIMALS)


def _ordered_topics(subject_documents: Iterable[dict[str, Any]]) -> dict[str, str]:
    """topic_id -> subject_id for the subjects' current syllabus, in syllabus order."""
    ordered: dict[str, str] = {}
    for subject in subject_documents:
        for topic in topics.find_by_subject_ordered(subject["_id"], subject["syllabus_version"]):
            ordered[str(topic["_id"])] = str(subject["_id"])
    return ordered


def item_for(candidate: Candidate, cards: list[RankedResource]) -> RecommendationItem:
    chosen = candidate.indicator
    return RecommendationItem(
        topic_id=candidate.topic_id,
        subject_id=candidate.subject_id,
        reason=candidate.reason,
        label=chosen.label,
        evidence_count=chosen.n,
        method=chosen.method,
        smoothed_score=_round(chosen.s),
        s_rank=round(chosen.s_rank, DECIMALS),
        focus_question_type=candidate.focus_question_type,
        practice=PracticeHint(subject_id=candidate.subject_id, topic_ids=[candidate.topic_id]),
        resources=cards,
        evidence=evidence_refs(chosen),
    )


def evidence_refs(chosen: TopicIndicator) -> list[EvidenceRef]:
    """The marked answers that counted for this topic, as references only (A1.19)."""
    return [
        EvidenceRef(
            attempt_id=item.attempt_id,
            evaluation_revision=item.evaluation_revision,
            question_id=item.question_id,
        )
        for item in chosen.kept
    ]


def _opened(user_id: ObjectId, documents: list[dict[str, Any]]) -> set[str]:
    ids = [document["_id"] for document in documents]
    return {str(value) for value in activity_events.opened_resource_ids(user_id, ids)}


def _cold_start(user_id: ObjectId, subject: dict[str, Any] | None) -> RecommendationsOut:
    scope = [subject] if subject is not None else subjects.find_compulsory_ordered()
    topic_subjects = _ordered_topics(scope)
    documents = resources.find_published_by_topics([ObjectId(t) for t in topic_subjects])
    opened = _opened(user_id, documents)
    by_id = {str(document["_id"]): document for document in documents}
    groups: dict[str, list[RankedResource]] = {}
    for topic_id, resource_id in cold_start_select(list(topic_subjects), documents, opened):
        document = by_id[resource_id]
        card = RankedResource(
            **card_fields(document), rank=None, inputs=None, revision=document.get("revision")
        )
        groups.setdefault(topic_id, []).append(card)
    items = [
        item_for(
            Candidate(
                topic_id,
                topic_subjects[topic_id],
                evidence.untried(topic_id),
                None,
                Reason.NOT_PRACTISED,
            ),
            cards,
        )
        for topic_id, cards in groups.items()
    ]
    message = MESSAGE_COLD_START if items else MESSAGE_EMPTY
    return RecommendationsOut(
        rule_version=RULE_VERSION, cold_start=True, message=message, items=items
    )


def _ranked_out(
    user_id: ObjectId,
    scored: list[ScoredItem],
    subject: dict[str, Any] | None,
    question_type: str | None,
) -> RecommendationsOut:
    if subject is not None:
        scope = [subject]
    else:
        scope = subjects.find_by_ids_ordered({ObjectId(item.subject_id) for item in scored})
    topic_subjects = _ordered_topics(scope)
    topic_candidates = candidates(topic_subjects, evidence.topic_indicators(scored), question_type)
    if not topic_candidates:
        message = MESSAGE_ALL_STRONG if topic_subjects else MESSAGE_EMPTY
        return RecommendationsOut(
            rule_version=RULE_VERSION, cold_start=False, message=message, items=[]
        )
    documents = resources.find_published_by_topics([ObjectId(t) for t in topic_candidates])
    by_id = {str(document["_id"]): document for document in documents}
    chosen = select(rank_resources(documents, topic_candidates, _opened(user_id, documents)))
    groups: dict[str, list[RankedResource]] = {}
    for entry in chosen:  # already in rank order, so each topic's first entry is its best
        inputs = RankInputs(
            need=round(entry.need, DECIMALS),
            type_match=entry.type_match,
            not_opened=entry.not_opened,
        )
        document = by_id[entry.resource_id]
        card = RankedResource(
            **card_fields(document),
            rank=entry.rank,
            inputs=inputs,
            revision=document.get("revision"),
        )
        groups.setdefault(entry.topic_id, []).append(card)
    best = {topic_id: cards[0].rank for topic_id, cards in groups.items()}
    order = sorted(groups, key=lambda topic_id: (-best[topic_id], topic_id))
    items = [item_for(topic_candidates[topic_id], groups[topic_id]) for topic_id in order]
    message = MESSAGE_RANKED if items else MESSAGE_EMPTY
    return RecommendationsOut(
        rule_version=RULE_VERSION, cold_start=False, message=message, items=items
    )


def build_for_user(user_id: ObjectId, query: RecommendationQuery) -> RecommendationsOut:
    """API-20. Server-side only: the request carries filters, never a score."""
    subject = None
    if query.subject_id is not None:
        subject = subjects.find_by_id(ObjectId(query.subject_id))
        if subject is None:
            raise AppError(404, "NOT_FOUND", "The subject was not found.")
    question_type = query.question_type.value if query.question_type is not None else None
    scored = evidence.load_scored_items(
        user_id,
        subject["_id"] if subject is not None else None,
        question_type,
        query.from_,
        query.to,
    )
    if not scored:
        out = _cold_start(user_id, subject)
    else:
        out = _ranked_out(user_id, scored, subject, question_type)
    # A separate advisory list (D40); it never changes the items above.
    reviews = concept_reviews.for_user(
        user_id,
        subject["_id"] if subject is not None else None,
        question_type,
        query.from_,
        query.to,
    )
    return out.model_copy(update={"items": name_items(out.items), "concept_reviews": reviews})


def name_items(items: list[RecommendationItem]) -> list[RecommendationItem]:
    """Add the topic and subject names, so a card can say where a suggestion belongs."""
    topic_names = {
        str(row["_id"]): row["name"]
        for row in topics.find_by_ids([ObjectId(item.topic_id) for item in items])
    }
    subject_names = {
        str(row["_id"]): row["name"]
        for row in subjects.find_by_ids_ordered({ObjectId(item.subject_id) for item in items})
    }
    return [
        item.model_copy(
            update={
                "topic_name": topic_names.get(item.topic_id),
                "practice_available": bool(question_versions.find_published_ids(
                    ObjectId(item.subject_id), [ObjectId(item.topic_id)]
                )),
                "subject_name": subject_names.get(item.subject_id),
            }
        )
        for item in items
    ]


def has_published_resource(topic_id: str) -> bool:
    """True when at least one PUBLISHED resource is tagged with the topic."""
    return bool(resources.find_published_by_topics([ObjectId(topic_id)]))


def neediest_topic(user_id: ObjectId) -> Candidate | None:
    """The topic to work on first, whether or not it has a published resource.

    Used by the next action (FR-070) when no resource can be recommended, so the student is
    told which topic needs work and that it has no approved material yet. Same rule as
    `build_for_user`: the lowest rank score first, ties in syllabus order; a student with no
    marked practice gets the first topic of the approved syllabus. None when there is no
    syllabus topic or every topic is strong.
    """
    scored = evidence.load_scored_items(user_id, None, None, None, None)
    if not scored:
        topic_subjects = _ordered_topics(subjects.find_compulsory_ordered())
        for topic_id, subject_id in topic_subjects.items():
            return Candidate(
                topic_id, subject_id, evidence.untried(topic_id), None, Reason.NOT_PRACTISED
            )
        return None
    scope = subjects.find_by_ids_ordered({ObjectId(item.subject_id) for item in scored})
    topic_subjects = _ordered_topics(scope)
    found = candidates(topic_subjects, evidence.topic_indicators(scored), None)
    if not found:
        return None
    order = {topic_id: position for position, topic_id in enumerate(topic_subjects)}
    return min(found.values(), key=lambda c: (c.indicator.s_rank, order[c.topic_id]))
