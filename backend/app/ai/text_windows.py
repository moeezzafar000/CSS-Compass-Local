"""M05 preprocessing (FR-025, SRS 4.9): spaCy sentences and token-bounded answer windows.

The encoder input keeps negation, numbers and punctuation. There is no stopword removal and
no lemmatization. Every sentence and window keeps its character offsets in the ORIGINAL
answer, so evidence can always be shown exactly as the student wrote it. Only whitespace is
normalized, and only in the text handed to the encoder.

spaCy (`en_core_web_sm`) gives sentence boundaries plus the parts of speech and `neg` arcs
that the input checks and the built-in negation guard read. It does not touch scoring.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from app.ai.errors import ModelUnavailableError

SPACY_MODEL = "en_core_web_sm"

# Negation words spaCy does not always attach with a `neg` arc ("no separate homeland").
_NEGATION_WORDS = frozenset({"not", "n't", "never", "no", "neither", "nor", "without", "none"})


@lru_cache(maxsize=1)
def get_nlp() -> Any:
    try:
        import spacy

        # NER and lemmas are not needed; the parser gives sentences and `neg` arcs.
        return spacy.load(SPACY_MODEL, exclude=["ner", "lemmatizer"])
    except (ImportError, OSError) as exc:  # OSError: the model package is missing
        raise ModelUnavailableError(f"spaCy model {SPACY_MODEL} is not available") from exc


@dataclass(frozen=True)
class Span:
    """A piece of the original answer: `text == answer[start:end]`."""

    start: int
    end: int
    text: str

    @property
    def encoder_text(self) -> str:
        """Whitespace-normalized text for the encoder. Nothing else changes."""
        return " ".join(self.text.split())


@dataclass(frozen=True)
class Sentence(Span):
    word_count: int = 0
    has_verb: bool = False
    # Offsets (in the original answer) of negation tokens, e.g. "not", "never", "no".
    negations: tuple[tuple[int, int], ...] = ()


@dataclass(frozen=True)
class Window(Span):
    # Indices into `AnalysedAnswer.sentences`; empty for a piece of an overlong sentence.
    sentence_ids: tuple[int, ...] = ()
    token_count: int = 0


@dataclass(frozen=True)
class AnalysedAnswer:
    text: str
    sentences: tuple[Sentence, ...]
    content_words: tuple[str, ...] = field(default=())  # lowercased, no stopwords/punct

    @property
    def word_count(self) -> int:
        return sum(s.word_count for s in self.sentences)


def _is_negation(token: Any) -> bool:
    if token.dep_ == "neg" or token.lower_ in _NEGATION_WORDS:
        # "not only ... but also" is emphasis, not negation.
        nxt = token.nbor(1) if token.i + 1 < len(token.doc) else None
        return not (token.lower_ == "not" and nxt is not None and nxt.lower_ == "only")
    return False


def analyse(text: str) -> AnalysedAnswer:
    """Split the original answer into sentences with offsets. Never edits the text."""
    doc = get_nlp()(text)
    sentences: list[Sentence] = []
    content: list[str] = []
    for sent in doc.sents:
        words = [t for t in sent if not (t.is_punct or t.is_space)]
        if not words:
            continue
        start, end = sent.start_char, sent.end_char
        raw = text[start:end]  # spaCy spans can carry the following whitespace
        start += len(raw) - len(raw.lstrip())
        end -= len(raw) - len(raw.rstrip())
        sentences.append(
            Sentence(
                start=start,
                end=end,
                text=text[start:end],
                word_count=len(words),
                has_verb=any(t.pos_ in ("VERB", "AUX") for t in words),
                negations=tuple((t.idx, t.idx + len(t.text)) for t in words if _is_negation(t)),
            )
        )
        content.extend(t.lower_ for t in words if t.is_alpha and not t.is_stop)
    return AnalysedAnswer(text=text, sentences=tuple(sentences), content_words=tuple(content))


def _split_overlong(
    answer: AnalysedAnswer,
    sentence: Sentence,
    count_tokens: Callable[[str], int],
    max_tokens: int,
    overlap_tokens: int,
) -> list[Window]:
    """SRS 4.9: an overlong sentence becomes `max_tokens` windows with `overlap_tokens` overlap.

    Words are spaCy-free whitespace pieces with their offsets; each word's encoder token count
    is summed, which matches WordPiece because it never merges across spaces.
    """
    words = [
        (m.start() + sentence.start, m.end() + sentence.start)
        for m in re.finditer(r"\S+", sentence.text)
    ]
    costs = [max(1, count_tokens(answer.text[s:e])) for s, e in words]
    windows: list[Window] = []
    first = 0
    while first < len(words):
        last, total = first, 0
        while last < len(words) and (total + costs[last] <= max_tokens or last == first):
            total += costs[last]
            last += 1
        start, end = words[first][0], words[last - 1][1]
        windows.append(Window(start=start, end=end, text=answer.text[start:end], token_count=total))
        if last >= len(words):
            break
        # Step back far enough to repeat about `overlap_tokens` tokens, always moving forward.
        back, kept = last, 0
        while back - 1 > first and kept + costs[back - 1] <= overlap_tokens:
            back -= 1
            kept += costs[back]
        first = back
    return windows


def build_windows(
    answer: AnalysedAnswer,
    count_tokens: Callable[[str], int],
    max_tokens: int = 180,
    overlap_tokens: int = 30,
) -> list[Window]:
    """Join adjacent sentences until a window reaches `max_tokens`; overlap by one sentence.

    `count_tokens` is the encoder's own tokenizer count (without special tokens), so a
    window never gets silently truncated by the model (FR-025: text after the first model
    window is still represented).
    """
    sents = answer.sentences
    costs = [count_tokens(s.encoder_text) for s in sents]
    windows: list[Window] = []
    i = 0
    while i < len(sents):
        if costs[i] > max_tokens:
            windows.extend(
                _split_overlong(answer, sents[i], count_tokens, max_tokens, overlap_tokens)
            )
            i += 1
            continue
        j, total = i, 0
        while j < len(sents) and total + costs[j] <= max_tokens:
            total += costs[j]
            j += 1
        start, end = sents[i].start, sents[j - 1].end
        windows.append(
            Window(
                start=start,
                end=end,
                text=answer.text[start:end],
                sentence_ids=tuple(range(i, j)),
                token_count=total,
            )
        )
        if j >= len(sents):
            break
        i = j - 1 if j - 1 > i else j  # one sentence of overlap, always moving forward
    return windows
