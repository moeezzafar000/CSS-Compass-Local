"""M08 learning assistant: API-25 POST /assistant/guidance (SRS 4.9.3, UC-08, FR-041 to 045).

Core mode only, labelled "Retrieved guidance". No generative model runs, so the assistant
never writes answer text:

1. Validate the topic (422) and count the call against 20 per student per hour (429).
2. `retrieval.search` within the topic: at most five PUBLISHED resources whose best chunk
   qualifies by similarity or explicit source lookup. Otherwise return NO_CONTEXT, never a
   weak guess. Status and revision are re-read at search time, so withdrawn sources and stale
   chunks are never shown (FR-045, IT-07).
3. By mode:
   - EXPLAIN (FR-042): the matching passages with their sources.
   - OUTLINE (FR-043): a reviewed template (`outline_templates`) plus, under its points
     section, distinct sentences ranked by meaning, question intent, section and proximity,
     copied exactly with their offsets.
   - IMPROVE (FR-044): the template, the `writing_checks` layout rules that advise a change,
     and a short selection of source-linked prompts for possible omissions or conflicts. Every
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
    "rules. A suggestion is not a mark or a comprehensive fact check."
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


def readings(topic_id: str) -> list[dict[str, str]]:
    topic, _ = _topic(topic_id)
    try:
        return retrieval.available_readings(topic["_id"], get_encoder())
    except ModelUnavailableError as exc:
        raise _model_unavailable() from exc


def guidance(request: GuidanceRequest, user_id: ObjectId) -> GuidanceResponse:
    topic, subject = _topic(request.topic_id)
    _check_rate(user_id)
    try:
        encoder = get_encoder()
        result = retrieval.search(
            request.query, topic_id=topic["_id"], encoder=encoder,
            context_resource_id=ObjectId(request.context_resource_id) if request.context_resource_id else None,
        )
        response = _respond(request, topic, subject, result, encoder)
        if not result.hits and result.reading:
            response.guidance = (
                "The library lists this source, but I couldn't find a supporting passage "
                "in the approved text for this topic. Open the library entry to read the source."
            )
        elif not result.hits and request.context_resource_id:
            response.guidance = "This reading does not have enough matching evidence. Clear context to search the whole topic."
        elif not result.hits and re.search(r"\b(it|this|that|they|these|he|she)\b", request.query, re.I):
            response.guidance = "Name the event, person or idea in your question, or select a previous reading for context."
        return response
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
    points = _key_points(request.query, hits, encoder, ranked=request.mode is GuidanceMode.EXPLAIN) if hits else []
    outline = None
    suggestions: list[Suggestion] = []
    if request.mode is not GuidanceMode.EXPLAIN:
        outline = _outline(template, points)
    if request.mode is GuidanceMode.IMPROVE:
        draft = request.draft_text or ""
        suggestions = _layout_suggestions(draft, subject_code, request.query)
        missing = _missing_points(draft, points, encoder)
        suggestions = missing[:1] + suggestions[:2] if suggestions else missing[:2]
        # Link only to live, topic-scoped text that actually contains the supporting fact.
        from app.services.claim_checks import ADVICE, lahore_checks, supported_checks
        for hit in hits:
            flags = [key for key, anchor in supported_checks(draft, title=hit.title)
                     if anchor.casefold() in hit.excerpt.casefold()]
            if hit.title == "The Lahore Resolution of 1940" and "1940" in hit.excerpt:
                flags.extend(lahore_checks(draft))
            if flags:
                suggestions.insert(0, Suggestion(rule_id="review:event", title="Check this claim",
                    message=ADVICE[flags[0]] + " Revise the sentence and explain the correction in your own words.", resource=_citation(hit, hit.start, hit.end)))
                break
        suggestions = suggestions[:3]
    ok = result.status is retrieval.RetrievalStatus.OK
    return GuidanceResponse(
        reading={"resource_id": result.reading[0], "title": result.reading[1]} if result.reading else None,
        status=GuidanceStatus.OK if ok else GuidanceStatus.NO_CONTEXT,
        mode=request.mode,
        guidance=_summary(len(hits), topic["name"]),
        topic=TopicRef(
            id=str(topic["_id"]),
            name=topic["name"],
            subject_id=str(topic["subject_id"]),
            subject_name=subject["name"] if subject else None,
        ),
        highlights=points[:2] if request.mode is GuidanceMode.EXPLAIN else [],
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


def _in_intro(excerpt: str, offset: int) -> bool:
    return not re.search(r"^##+\s", excerpt[:offset], re.M)


def _key_points(
    query: str, hits: list[retrieval.Hit], encoder: SentenceEncoder, *, ranked: bool = False
) -> list[OutlinePoint]:
    """For each passage, the sentences closest to the query, copied with body offsets."""
    candidates: list[tuple[int, int, int, str]] = []  # hit index, start, end, text
    for n, hit in enumerate(hits):
        for sentence in analyse(hit.excerpt).sentences:
            for start, end in _lines(hit.excerpt, sentence.start, sentence.end):
                text = hit.excerpt[start:end]
                if text.endswith("?") or "https://" in text or text.startswith("Study guide"):
                    continue
                candidates.append((n, start, end, text))
    if not candidates:
        return []
    query_vectors = _encode(encoder, _units(query, encoder))
    scores = (_encode(encoder, [c[3] for c in candidates]) @ query_vectors.T).max(axis=1)
    # Sentence similarity alone misses pronouns in answers such as "It asked ...".
    # Use the passage score and nearest section heading for context, within eligible hits.
    words = set(retrieval.title_key(query).split())
    dates = retrieval.full_dates(query)
    references = retrieval.numbered_references(query)
    focus = retrieval.focus_terms(query)
    wants_proposal = bool(words & {"demand", "demands", "demanded", "seek", "sought",
                                  "arrangement", "propose", "proposal", "requested", "ask"})
    wants_effect = bool(words & {"why", "matter", "significance", "impact", "important", "effects"})
    wants_date = bool(words & {"when", "date", "year"})
    terms = {w for w in words if len(w) >= 4} - {"what", "when", "which", "explain", "were", "does"}

    def relevance(i):
        n, start, _, text = candidates[i]
        hit = hits[n]
        tokens = set(retrieval.title_key(text).split())
        headings = re.findall(r"^#+\s+(.+)$", hit.excerpt[:start], re.M)
        heading = headings[-1].casefold() if headings else ""
        weight = float(scores[i]) + 0.4 * hit.score + 0.05 * len(terms & tokens)
        if dates and dates & retrieval.full_dates(text):
            weight += 1.0
        if references:
            weight += 0.9 * len(references & retrieval.numbered_references(text))
            if re.match(r"^(Article|Clause|Rule|Section) \d+ ", text):
                weight += 0.25
        # Opening paragraphs usually define the concept. Worked examples,
        # exercises and later caveats need stronger evidence to displace them.
        intro = not heading or retrieval.title_key(heading) == retrieval.title_key(hit.title)
        if intro and hit.start == 0 and not (wants_date or wants_proposal or "who" in words):
            weight += 0.19
            if "how" in words and focus <= retrieval.focus_terms(hit.title):
                weight += 0.45 if start < len(hit.title) + 10 else 0.22
        if not (wants_date or wants_proposal or "who" in words):
            weight += 0.09 * len(focus & retrieval.focus_terms(text))
        if "happens" in words or "affect" in words:
            if tokens & {"if", "when", "increases", "decreases", "requires", "changes"}:
                weight += 0.28
        if text.startswith(("Its ", "Their ", "These ")) and not (terms & tokens):
            weight -= 0.20
        if wants_date or "who" in words:
            if tokens & terms & {"moved", "adopted", "passed", "founded", "established", "signed"}:
                weight += 0.38
        if wants_proposal:
            if tokens & {"asked", "demanded", "proposed", "urged", "requested", "sought"} or "called for" in text.casefold():
                weight += 0.42
            if "demand" in heading and tokens & {"asked", "demanded", "required", "proposed"}:
                weight += 0.68
            # Prefer the full proposal over a brief date or timeline entry.
            if "demand" in heading and len(tokens) >= 12 and "asked" in tokens:
                weight += 0.35
            if "asked how" in text.casefold():
                weight -= 0.40
        if wants_effect:
            if re.search(r"why|significance|impact|consequence", heading):
                weight += 0.42
            if tokens & {"therefore", "because", "result", "replaced", "led", "shifted"}:
                weight += 0.35
        if wants_date and re.search(r"\b[12]\d{3}\b", text):
            weight += 0.28
            if re.search(r"\b\d{1,2} [A-Z][a-z]+ \d{4}\b", text):
                weight += 0.25
        if "who" in words and re.search(r"\b[A-Z][a-z]+ [A-Z][a-z]+", text):
            weight += 0.12
        if wants_date and not re.search(r"\b[12]\d{3}\b", text):
            weight -= 0.4
        if "worked example" in heading and not (words & {"example", "calculate", "illustrate"}):
            weight -= 0.12
        if "practice" in heading or "try it" in heading:
            weight -= 0.35
        return weight

    picks = []
    seen = []
    counts = {}
    weights = [relevance(i) for i in range(len(candidates))]
    order = sorted(range(len(candidates)), key=weights.__getitem__, reverse=True)
    # Retain distinct supporting points from the same section for an outline.
    lead = candidates[order[0]]
    lead_tokens = set(retrieval.title_key(lead[3]).split())
    for i in order:
        n, start, _, text = candidates[i]
        tokens = set(retrieval.title_key(text).split())
        if any(len(tokens & other) / max(1, len(tokens | other)) >= 0.72 for other in seen):
            continue
        if counts.get(n, 0) >= POINTS_PER_PASSAGE:
            continue
        adjacent = (n == lead[0] and 0 <= start - lead[2] < 5
                    and text.startswith(("It also ", "This ", "They also ", "As a result", "Therefore")))
        if picks and len(dates) == 1 and dates <= retrieval.full_dates(lead[3]):
            # Keep the next sentence of the same paragraph when it continues
            # the dated statement, without pulling in a different event.
            if n != lead[0] or start < lead[2] or "\n" in hits[n].excerpt[lead[2]:start]:
                continue
            if set(re.findall(r"\b[12]\d{3}\b", text)) - words:
                continue
            adjacent = start - lead[2] < 5
        if picks and references:
            if not ((retrieval.numbered_references(text) & references) - retrieval.numbered_references(lead[3])):
                continue
        same_intro = (n == lead[0] and 0 <= start - lead[2] < 5
                      and _in_intro(hits[n].excerpt, start))
        if same_intro and (lead_tokens & {"objectives", "goals", "steps", "types", "reasons"}
                           or ("how" in words and focus <= retrieval.focus_terms(hits[n].title))):
            adjacent = True
        if picks and wants_effect and n != lead[0] and not (tokens & {"because", "led", "therefore", "result"}):
            continue
        if picks and wants_date and not (tokens & terms) and not adjacent:
            continue
        if picks and n != lead[0] and not references and weights[i] < weights[picks[0]] - 0.30:
            continue
        if (wants_proposal and picks and not adjacent and n != lead[0]
                and not (tokens & (terms - {"demand", "arrangement", "seek"}))):
            continue
        if wants_proposal and picks and "asked" in tokens and "asked" in seen[0] and len(tokens) < 12:
            continue
        if picks and not adjacent and not references and scores[i] < POINT_FOUND_AT and weights[i] < 0.85:
            continue
        if picks and not adjacent and not references and weights[i] < weights[picks[0]] - 0.64:
            continue
        seen.append(tokens)
        if adjacent:
            picks.insert(1, i)
        else:
            picks.append(i)
        counts[n] = counts.get(n, 0) + 1
        if len(picks) == 5:
            break

    points = []
    for i in picks if ranked and not references else sorted(picks):
        n, start, end, text = candidates[i]
        hit = hits[n]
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
