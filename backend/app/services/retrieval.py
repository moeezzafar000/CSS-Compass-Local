"""M08 retrieval: chunk published resource text, store MiniLM vectors, search them (SRS 4.9.3).

- Corpus: PUBLISHED resources with a team-entered Markdown body, plus the text read from an
  attached PDF (M02, `file_text`) when the resource's source records a permission basis, as
  for download. No VIDEO links, no PAPER entries, no OCR: a scanned PDF has no text. A closing
  "References" section is left out of a Markdown body. Withdrawn
  or edited resources drop out because every search re-reads the resource's status and revision
  and only uses chunks of that exact revision.
- Chunks: the M05 spaCy sentences joined into token-bounded windows (one sentence overlap),
  with character offsets into the original `body_markdown`.
- Search: filter by subject/topic first, then NumPy cosine similarity over the chunk vectors
  (vectors are L2-normalized, so a dot product). At most five distinct resources; below the
  threshold only explicit title or paired provision lookups and verified title matches qualify.

No score is invented when the model is missing: `ModelUnavailableError` reaches the caller.
"""

import hashlib
import json
import re
import time
import unicodedata
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import numpy as np
from bson import ObjectId

from app.ai.encoder import SentenceEncoder, get_encoder
from app.ai.text_windows import analyse, build_windows
from app.config import get_settings
from app.repositories import resource_chunks, resources
from app.services import resource_sources

CHUNK_TOKENS = 180  # same window budget as M05 answers; MiniLM's limit is 256
CHUNKER_VERSION = 2  # bump when the chunking rules change, so every chunk is rebuilt
DEFAULT_THRESHOLD = 0.45  # SRS 4.9.3 starting value; tune on the retrieval dev queries only
MAX_RESULTS = 5  # FR-045
MAX_QUERY_CHARS = 1000  # FR-041
# A "References" heading with no heading after it: a note's closing list of links.
_CLOSING_REFERENCES = re.compile(
    r"^#{1,6}[ \t]+References[ \t]*$(?![\s\S]*^#{1,6}[ \t])", re.MULTILINE | re.IGNORECASE
)


BODY = "body"
FILE = "file"


class RetrievalStatus(StrEnum):
    OK = "OK"
    INSUFFICIENT_EVIDENCE = "INSUFFICIENT_EVIDENCE"


@dataclass(frozen=True)
class Chunk:
    chunk_no: int
    start: int  # offsets into the resource's body_markdown
    end: int
    text: str
    token_count: int


@dataclass(frozen=True)
class Hit:
    resource_id: str
    title: str
    type: str
    revision: int
    chunk_no: int
    start: int
    end: int
    excerpt: str
    score: float
    field: str = BODY  # "file": start/end point into the text read from the PDF, not the body


@dataclass(frozen=True)
class RetrievalResult:
    status: RetrievalStatus
    hits: list[Hit]
    threshold: float
    model_hash: str
    best_score: float | None  # highest similarity seen, even when below the threshold


@dataclass
class SyncReport:
    indexed: list[str] = field(default_factory=list)
    removed: int = 0
    unchanged: int = 0
    chunks: int = 0
    remaining: int = 0  # still to index when a time budget ran out; the next call goes on


def model_hash(encoder: SentenceEncoder) -> str:
    """Names the encoder plus the chunking rules. Chunks under another hash are stale."""
    settings = {
        "model_id": encoder.model_id,
        "chunk_tokens": _chunk_tokens(encoder),
        "chunker_version": CHUNKER_VERSION,
    }
    digest = hashlib.sha256(json.dumps(settings, sort_keys=True).encode("utf-8"))
    return digest.hexdigest()[:16]


def _chunk_tokens(encoder: SentenceEncoder) -> int:
    return min(CHUNK_TOKENS, encoder.max_tokens - 2)  # 2 = [CLS] and [SEP]


def chunk_text(text: str, encoder: SentenceEncoder) -> list[Chunk]:
    """Token-bounded chunks with offsets into `text`; `text[c.start:c.end] == c.text`."""
    windows = build_windows(analyse(text), encoder.count_tokens, max_tokens=_chunk_tokens(encoder))
    return [
        Chunk(chunk_no=n, start=w.start, end=w.end, text=w.text, token_count=w.token_count)
        for n, w in enumerate(windows)
    ]


def _study_text(body: str) -> str:
    """The part of a note worth quoting: its reference list matches questions but says nothing.

    Only the end is cut, so chunk offsets still point into the original body.
    """
    references = _CLOSING_REFERENCES.search(body)
    return body[: references.start()] if references else body


def _encode(encoder: SentenceEncoder, texts: list[str]) -> np.ndarray:
    return encoder.encode([" ".join(t.split()) for t in texts])


def _rows(text: str, encoder: SentenceEncoder, field: str, first_no: int) -> list[dict[str, Any]]:
    chunks = chunk_text(text, encoder)
    vectors = _encode(encoder, [c.text for c in chunks]) if chunks else np.zeros((0, 0))
    return [
        {
            "chunk_no": first_no + c.chunk_no,
            "field": field,
            "start": c.start,
            "end": c.end,
            "text": c.text,
            "token_count": c.token_count,
            "vector": [float(x) for x in vector],
        }
        for c, vector in zip(chunks, vectors, strict=True)
    ]


def _file_may_be_read(document: dict[str, Any]) -> bool:
    """PDF text is quoted to students only when the PDF could be handed out (source cleared)."""
    return bool(document.get("file_text")) and resource_sources.cleared_for_download(
        document["source_id"]
    )


def index_resource(document: dict[str, Any], encoder: SentenceEncoder) -> int:
    """(Re)build one resource's chunks. Returns how many chunks were stored."""
    body = document.get("body_markdown")
    rows = _rows(_study_text(body), encoder, BODY, 0) if isinstance(body, str) else []
    if _file_may_be_read(document):
        rows += _rows(document["file_text"], encoder, FILE, len(rows))
    resource_chunks.replace_for_resource(
        document["_id"], document["revision"], model_hash(encoder), rows
    )
    return len(rows)


def sync(
    encoder: SentenceEncoder | None = None,
    rebuild: bool = False,
    budget_seconds: float | None = None,
    clock: Callable[[], float] = time.monotonic,
) -> SyncReport:
    """Bring `resource_chunks` in line with the published resources. Safe to run again.

    Indexes new or changed resources, drops chunks of withdrawn/unpublished resources and of
    other models. `rebuild=True` re-chunks everything (after a model or threshold study).
    `budget_seconds` stops after the resource that uses up the budget and reports the rest in
    `remaining`, so the worker can mark attempts between batches (A1.22).
    """
    encoder = encoder or get_encoder()
    started = clock()
    current_hash = model_hash(encoder)
    report = SyncReport(removed=resource_chunks.delete_other_models(current_hash))
    wanted = {row["_id"]: row["revision"] for row in resources.find_searchable({})}
    have = resource_chunks.indexed_versions(current_hash)
    report.removed += resource_chunks.delete_for_resources(set(have) - set(wanted))
    todo = [rid for rid, rev in wanted.items() if rebuild or have.get(rid) != rev]
    report.unchanged = len(wanted) - len(todo)
    documents = resources.find_searchable_bodies(todo)
    for position, document in enumerate(documents):
        if budget_seconds is not None and position and clock() - started >= budget_seconds:
            report.remaining = len(documents) - position
            break
        report.chunks += index_resource(document, encoder)
        report.indexed.append(str(document["_id"]))
    return report


def sync_if_enabled(budget_seconds: float | None = None) -> SyncReport | None:
    """The worker's call: `sync()` when the model is switched on, else None (nothing to build)."""
    if not get_settings().semantic_model_enabled:
        return None
    return sync(budget_seconds=budget_seconds)


def _filters(subject_id: ObjectId | None, topic_id: ObjectId | None) -> dict[str, Any]:
    filters: dict[str, Any] = {}
    if subject_id is not None:
        filters["subject_id"] = subject_id
    if topic_id is not None:
        filters["topic_ids"] = topic_id
    return filters


def _query_vectors(query: str, encoder: SentenceEncoder) -> np.ndarray:
    """One vector per query window; a long query is split instead of silently truncated."""
    if encoder.count_tokens(query) <= _chunk_tokens(encoder):
        return _encode(encoder, [query])
    return _encode(encoder, [c.text for c in chunk_text(query, encoder)])


def title_key(text: str) -> str:
    folded = unicodedata.normalize("NFKD", text.casefold())
    return " ".join(
        re.findall(r"[^\W_]+", "".join(c for c in folded if not unicodedata.combining(c)))
    )


def focus_terms(text: str) -> set[str]:
    """Small lexical tie-breaker for short questions and inflected title words."""
    skip = {"what", "when", "where", "which", "with", "that", "from", "about", "this",
            "does", "explain", "would", "should", "have", "were", "into", "their"}
    return {re.sub(r"(?:ing|ed|s|e)$", "", word) if len(word) > 4 else word
            for word in title_key(text).split() if len(word) >= 4 and word not in skip}


def numbered_references(text: str) -> set[str]:
    normalized = re.sub(
        r"\b(article|section|clause|rule)s? (\d+[a-z]?) (?:and|vs|versus) (\d+[a-z]?)\b",
        r"\1 \2 and \1 \3",
        title_key(text),
    )
    return set(re.findall(r"\b(?:article|section|clause|rule)\s+\d+[a-z]?\b", normalized))


def _needs_antecedent(query: str) -> bool:
    """Expand short references only. A new question must match on its own."""
    words = set(title_key(query).split())
    return bool(words & {"it", "its", "this", "that", "they", "their", "he", "she"}) and words <= {
        "it", "its", "this", "that", "they", "their", "he", "she", "why", "when", "where", "how",
        "who", "what", "was", "is", "are", "were", "did", "does", "do", "the", "a", "of", "for",
        "matter", "important", "significant", "significance", "impact", "effects", "causes",
        "happen", "happened", "mean", "demand", "moved", "adopted", "passed", "proposed",
        "explain", "role", "consequences", "change", "achieve", "calculated",
    }


def search(
    query: str,
    *,
    subject_id: ObjectId | None = None,
    topic_id: ObjectId | None = None,
    context_resource_id: ObjectId | None = None,
    limit: int = MAX_RESULTS,
    threshold: float = DEFAULT_THRESHOLD,
    encoder: SentenceEncoder | None = None,
) -> RetrievalResult:
    """Rank eligible chunks with query coverage. Resolve explicit references and title searches.

    The caller (API-25) validates the topic and the 1,000-character limit and maps
    `ModelUnavailableError` to 503 or a retrieval-unavailable state.
    """
    if not query.strip():
        raise ValueError("query must contain text")
    encoder = encoder or get_encoder()
    current_hash = model_hash(encoder)
    candidates = {
        row["_id"]: row for row in resources.find_searchable(_filters(subject_id, topic_id))
    }
    if context_resource_id is not None:
        # Filter inside the existing publication and topic boundary. Re-read the
        # title on the server so a client cannot inject text into the evidence.
        candidates = {rid: row for rid, row in candidates.items() if rid == context_resource_id}
    versions = {rid: row["revision"] for rid, row in candidates.items()}
    chunks = _readable(resource_chunks.find_for_resources(versions, current_hash), candidates)
    empty = RetrievalResult(
        RetrievalStatus.INSUFFICIENT_EVIDENCE, [], threshold, current_hash, None
    )
    if not chunks:
        return empty
    matrix = np.asarray([c["vector"] for c in chunks], dtype=np.float32)
    search_text = query
    if context_resource_id is not None and _needs_antecedent(query):
        search_text += " " + candidates[context_resource_id]["title"]
    vectors = _query_vectors(search_text, encoder)
    scores = (matrix @ vectors.T).max(axis=1)
    key = title_key(query)
    words = set(key.split())
    terms = focus_terms(query)
    refs = numbered_references(query)
    best: dict[ObjectId, int] = {}
    weights: dict[ObjectId, float] = {}
    for i, chunk in enumerate(chunks):
        rid = chunk["resource_id"]
        title = title_key(candidates[rid]["title"])
        # A comparison must actually contain both provisions. Do not substitute a
        # semantically similar but different provision, even from the same note.
        if refs and not refs <= numbered_references(chunk["text"]):
            continue
        exact = (key and title == key) or len(refs) >= 2
        if scores[i] < threshold and not (threshold == DEFAULT_THRESHOLD and exact):
            continue
        coverage = len(terms & focus_terms(chunk["text"]))
        weight = float(scores[i]) + 0.09 * min(coverage, 5)
        if rid not in best or weight > weights[rid]:
            best[rid], weights[rid] = i, weight

    # A long worked example can dilute a short how-to question. Require both a
    # full lexical title match and a MiniLM title match before using the intro.
    if not best and not refs and len(terms) >= 2 and threshold == DEFAULT_THRESHOLD:
        for i, chunk in enumerate(chunks):
            rid = chunk["resource_id"]
            name = candidates[rid]["title"]
            if chunk["chunk_no"] or not terms <= focus_terms(name) or not terms <= focus_terms(chunk["text"]):
                continue
            if encoder.count_tokens(name) <= _chunk_tokens(encoder):
                similarity = float(_encode(encoder, [name])[0] @ vectors[0])
                if similarity >= threshold:
                    best[rid] = i
            if len(best) == limit:
                break

    def rank(i: int) -> tuple[bool, float]:
        title = title_key(candidates[chunks[i]["resource_id"]]["title"])
        overlap = len(words.intersection(title.split())) / max(1, len(words))
        return bool(key and title == key), float(scores[i]) + 0.04 * overlap

    ranked = sorted(best.values(), key=rank, reverse=True)
    top_score = round(float(scores.max()), 4)
    hits = [
        _hit(chunks[i], candidates, float(scores[i]))
        for i in ranked
    ]
    if not hits:
        return RetrievalResult(empty.status, [], threshold, current_hash, top_score)
    return RetrievalResult(RetrievalStatus.OK, hits[:limit], threshold, current_hash, top_score)


def _readable(
    chunks: list[dict[str, Any]], candidates: dict[ObjectId, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Drop PDF-text chunks whose source no longer records a permission basis."""
    cleared: dict[ObjectId, bool] = {}
    kept = []
    for chunk in chunks:
        if chunk.get("field", BODY) == FILE:
            source_id = candidates[chunk["resource_id"]]["source_id"]
            if source_id not in cleared:
                cleared[source_id] = resource_sources.cleared_for_download(source_id)
            if not cleared[source_id]:
                continue
        kept.append(chunk)
    return kept


def _hit(chunk: dict[str, Any], candidates: dict[ObjectId, dict[str, Any]], score: float) -> Hit:
    resource = candidates[chunk["resource_id"]]
    return Hit(
        resource_id=str(chunk["resource_id"]),
        title=resource["title"],
        type=resource["type"],
        revision=chunk["revision"],
        chunk_no=chunk["chunk_no"],
        start=chunk["start"],
        end=chunk["end"],
        excerpt=chunk["text"],
        score=round(score, 4),
        field=chunk.get("field", BODY),
    )
