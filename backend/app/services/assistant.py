"""M08 learning assistant: API-25 POST /assistant/guidance (SRS 4.9.3, UC-08, FR-041 to 045).

Core mode only, labelled "Retrieved guidance". No generative model runs, so the assistant
never writes answer text:

1. Validate the topic (422) and count the call against 20 per student per hour (429).
2. `retrieval.search` within the topic: at most five PUBLISHED resources whose best chunk
   reaches the threshold; below it the answer is NO_CONTEXT (insufficient evidence), never a
   weak guess. Status and revision are re-read at search time, so withdrawn sources and stale
   chunks are never shown (FR-045, IT-07).
3. By mode:
   - EXPLAIN (FR-042): the matching passages with their sources.
   - OUTLINE (FR-043): a reviewed template (`outline_templates`) plus, under its points
     section, the sentences of each passage closest to the query (the best one, plus up to two
     more that reach the threshold), copied exactly with their offsets.
   - IMPROVE (FR-044): the template, the `writing_checks` layout rules that advise a change,
     and a link for each retrieved point that no part of the draft closely matches. Every
     suggestion names its rule. The draft is read only: never stored, logged or edited.

Without the encoder or spaCy the call fails with 503 MODEL_UNAVAILABLE; there is no fallback.
"""

import re
from typing import Any

import numpy as np
from bson import ObjectId

from app.ai.encoder import SentenceEncoder, get_encoder
from app.ai.errors import ModelUnavailableError
from app.ai.text_windows import analyse, build_windows
from app.errors import AppError
from app.repositories import subjects, topics
from app.schemas.assistant import (
    Citation,
    GuidanceMode,
    GuidanceRequest,
    GuidanceResponse,
    GuidanceStatus,
    Outline,
    OutlinePoint,
    OutlineSection,
    Passage,
    RetrievalInfo,
    Suggestion,
    TopicRef,
)
from app.schemas.common import FieldIssue
from app.services import outline_templates, retrieval, writing_checks
from app.services.outline_templates import OutlineTemplate
from app.services.rate_limit import SlidingWindowLimiter

RATE_LIMIT = 20  # per student per hour (contracts doc; the SRS gives no number)
POINT_FOUND_AT = retrieval.DEFAULT_THRESHOLD  # advisory only; not tuned on its own
MIN_POINT_WORDS = 4  # shorter sentences (headings, fragments) are not used as points
POINTS_PER_PASSAGE = 3  # at most this many sentences of one passage become outline points
_LIST_MARKER = re.compile(r"\s*(?:[-*+•]|\d+[.)])\s+")

guidance_limiter = SlidingWindowLimiter(limit=RATE_LIMIT, window_seconds=60 * 60)

METHOD = (
    "Passages are matched to your question by sentence similarity (all-MiniLM-L6-v2) within "
    "the chosen topic, using published study material only. Nothing is generated: outline "
    "points are sentences copied from those passages, and suggestions come from named "
    "layout rules. A suggestion is not a mark and does not check facts or reasoning."
)


def _unknown_topic() -> AppError:
    return AppError(
        422,
        "VALIDATION_FAILED",
        "This topic does not exist.",
        fields=[FieldIssue(path="topic_id", issue="unknown")],
    )


def _model_unavailable() -> AppError:
    return AppError(
        503,
        "MODEL_UNAVAILABLE",
        "The assistant is unavailable right now. Try again later.",
        retryable=True,
    )


def _check_rate(user_id: ObjectId) -> None:
    retry_after = guidance_limiter.acquire(user_id)
    if retry_after is not None:
        raise AppError(
            429,
            "RATE_LIMITED",
            f"You can ask the assistant {RATE_LIMIT} times an hour. Try again later.",
            retryable=True,
            headers={"Retry-After": str(retry_after)},
        )


def _topic(topic_id: str) -> tuple[dict[str, Any], dict[str, Any] | None]:
    topic = topics.find_by_id(ObjectId(topic_id))
    if topic is None:
        raise _unknown_topic()
    return topic, subjects.find_by_id(topic["subject_id"])


def guidance(request: GuidanceRequest, user_id: ObjectId) -> GuidanceResponse:
    topic, subject = _topic(request.topic_id)
    _check_rate(user_id)
    try:
        encoder = get_encoder()
        result = retrieval.search(request.query, topic_id=topic["_id"], encoder=encoder)
        return _respond(request, topic, subject, result, encoder)
    except ModelUnavailableError as exc:
        raise _model_unavailable() from exc


def _respond(
    request: GuidanceRequest,
    topic: dict[str, Any],
    subject: dict[str, Any] | None,
    result: retrieval.RetrievalResult,
    encoder: SentenceEncoder,
) -> GuidanceResponse:
    subject_code = subject["code"] if subject else None
    template = outline_templates.for_subject(subject_code)
    hits = result.hits
    points = _key_points(request.query, hits, encoder) if hits else []
    outline = None
    suggestions: list[Suggestion] = []
    if request.mode is not GuidanceMode.EXPLAIN:
        outline = _outline(template, points)
    if request.mode is GuidanceMode.IMPROVE:
        draft = request.draft_text or ""
        suggestions = _layout_suggestions(draft, subject_code, request.query)
        missing = _missing_points(draft, points, encoder)
        suggestions = missing[:2] + suggestions[:max(1, 3 - len(missing[:2]))]
        # Link only to live, topic-scoped text that actually contains the supporting fact.
        from app.services.claim_checks import ADVICE, lahore_checks, supported_checks
        for hit in hits:
            flags = [key for key, anchor in supported_checks(draft, title=hit.title)
                     if anchor.casefold() in hit.excerpt.casefold()]
            if hit.title == "The Lahore Resolution of 1940" and "1940" in hit.excerpt:
                flags.extend(lahore_checks(draft))
            if flags:
                suggestions.insert(0, Suggestion(rule_id="review:event", title="Check this claim",
                    message=ADVICE[flags[0]], resource=_citation(hit, hit.start, hit.end)))
                break
        suggestions = suggestions[:3]
    ok = result.status is retrieval.RetrievalStatus.OK
    return GuidanceResponse(
        status=GuidanceStatus.OK if ok else GuidanceStatus.NO_CONTEXT,
        mode=request.mode,
        guidance=_summary(len(hits), topic["name"]),
        topic=TopicRef(
            id=str(topic["_id"]),
            name=topic["name"],
            subject_id=str(topic["subject_id"]),
            subject_name=subject["name"] if subject else None,
        ),
        passages=[_passage(hit) for hit in hits],
        citations=[_citation(hit, hit.start, hit.end) for hit in hits],
        outline=outline,
        suggestions=suggestions,
        method=METHOD,
        retrieval=RetrievalInfo(
            threshold=result.threshold, best_score=result.best_score, model_hash=result.model_hash
        ),
    )


def _summary(count: int, topic_name: str) -> str:
    if not count:
        return (
            f"Not enough approved material in “{topic_name}” matches your question, so no "
            "passages are shown. Try other words, or open the topic's study material."
        )
    noun = "passage" if count == 1 else "passages"
    return f"{count} approved {noun} from “{topic_name}” matched your question."


def _citation(hit: retrieval.Hit, start: int, end: int) -> Citation:
    return Citation(
        resource_id=hit.resource_id,
        title=hit.title,
        revision=hit.revision,
        start=start,
        end=end,
        field=hit.field,
    )


def _passage(hit: retrieval.Hit) -> Passage:
    return Passage(
        **_citation(hit, hit.start, hit.end).model_dump(),
        type=hit.type,
        excerpt=hit.excerpt,
        score=hit.score,
    )


def _limit(encoder: SentenceEncoder) -> int:
    return min(retrieval.CHUNK_TOKENS, encoder.max_tokens - 2)


def _encode(encoder: SentenceEncoder, texts: list[str]) -> np.ndarray:
    return encoder.encode([" ".join(t.split()) for t in texts])


def _key_points(
    query: str, hits: list[retrieval.Hit], encoder: SentenceEncoder
) -> list[OutlinePoint]:
    """For each passage, the sentences closest to the query, copied with body offsets."""
    candidates: list[tuple[int, int, int, str]] = []  # hit index, start, end, text
    for n, hit in enumerate(hits):
        for sentence in analyse(hit.excerpt).sentences:
            for start, end in _lines(hit.excerpt, sentence.start, sentence.end):
                candidates.append((n, start, end, hit.excerpt[start:end]))
    if not candidates:
        return []
    query_vectors = _encode(encoder, _units(query, encoder))
    scores = (_encode(encoder, [c[3] for c in candidates]) @ query_vectors.T).max(axis=1)
    chosen: dict[int, list[int]] = {}  # passage -> its best candidates
    for i in sorted(range(len(candidates)), key=lambda i: float(scores[i]), reverse=True):
        picks = chosen.setdefault(candidates[i][0], [])
        # The best sentence always counts; more only if they also reach the threshold.
        if not picks or (len(picks) < POINTS_PER_PASSAGE and scores[i] >= POINT_FOUND_AT):
            picks.append(i)
    points = []
    for n in sorted(chosen):  # passages in retrieval rank, sentences in text order
        hit = hits[n]
        for i in sorted(chosen[n], key=lambda i: candidates[i][1]):
            _, start, end, text = candidates[i]
            citation = _citation(hit, hit.start + start, hit.start + end)
            points.append(OutlinePoint(text=text, citation=citation))
    return points


def _lines(text: str, start: int, end: int) -> list[tuple[int, int]]:
    """A sentence split at line breaks, without headings, list markers or short fragments.

    spaCy can join a Markdown heading to the next sentence; a point must be one clean line.
    """
    spans = []
    for line in re.finditer(r"[^\n]+", text[start:end]):
        a, b = start + line.start(), start + line.end()
        if text[a:b].lstrip().startswith("#"):
            continue
        marker = _LIST_MARKER.match(text, a, b)
        a = marker.end() if marker else a
        piece = text[a:b]
        a, b = a + len(piece) - len(piece.lstrip()), b - (len(piece) - len(piece.rstrip()))
        if len(text[a:b].split()) >= MIN_POINT_WORDS:
            spans.append((a, b))
    return spans


def _units(text: str, encoder: SentenceEncoder) -> list[str]:
    """Sentences that fit the encoder, plus token-bounded windows (nothing is truncated)."""
    analysed = analyse(text)
    limit = _limit(encoder)
    sentences = [s.text for s in analysed.sentences if encoder.count_tokens(s.text) <= limit]
    windows = [w.text for w in build_windows(analysed, encoder.count_tokens, max_tokens=limit)]
    return sentences + windows or [text[:1000]]


def _outline(template: OutlineTemplate, points: list[OutlinePoint]) -> Outline:
    return Outline(
        template_id=template.template_id,
        template_version=template.version,
        title=template.title,
        note=outline_templates.NOTE,
        sections=[
            OutlineSection(
                heading=section.heading,
                guidance=section.guidance,
                points=points if section.points else [],
            )
            for section in template.sections
        ],
    )


def _layout_suggestions(draft: str, subject_code: str | None, query: str) -> list[Suggestion]:
    kind = outline_templates.writing_kind(subject_code)
    # For a précis the student pastes the passage as the question, so the copy check uses it.
    passage = query if kind == "PRECIS" else None
    report = writing_checks.check_writing(draft, kind, None, passage)
    return [
        Suggestion(rule_id=f"writing:{check['id']}", title=check["label"], message=check["detail"])
        for check in report["checks"]
        if check["status"] == "advise"
    ]


def _missing_points(
    draft: str, points: list[OutlinePoint], encoder: SentenceEncoder
) -> list[Suggestion]:
    """A link for each retrieved point that no sentence or window of the draft closely matches.

    Similarity only: a match does not mean the point is explained correctly, and a miss may
    be a point the student chose to leave out.
    """
    if not points:
        return []
    draft_vectors = _encode(encoder, _units(draft, encoder))
    point_vectors = _encode(encoder, [p.text for p in points])
    best = (point_vectors @ draft_vectors.T).max(axis=1)
    return [
        Suggestion(
            rule_id="retrieval:point-not-found",
            title=f"Point from “{point.citation.title}”",
            message=(
                f"No part of your draft closely matches this point: “{point.text}” "
                "If it is relevant to the question, read the source and consider covering it."
            ),
            resource=point.citation,
        )
        for point, score in zip(points, best, strict=True)
        if score < POINT_FOUND_AT
    ]
