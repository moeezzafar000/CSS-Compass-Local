"""Writing checks on a written answer (M05/M09, FR-051, SRS 4.9 "essay and précis").

Simple, deterministic counts and layout checks: length against the word limit, paragraphs,
an opening and a closing paragraph, sentence length and repeated words. Précis answers also
get a title check, their length against the passage and a check for sentences copied from it.

These are advisory. Nothing here is a grade, a mark or part of the concept feedback, and it
never judges argument quality or facts. No model is needed (spaCy's stop-word list is a plain
Python set), so the checks always run, even when the semantic model is off.
"""

import re
from collections import Counter
from typing import Any, Literal

from spacy.lang.en.stop_words import STOP_WORDS

from app.services import writing_rules

WRITING_CHECK_VERSION = "writing-r1"

Status = Literal["ok", "advise", "info"]

LONG_SENTENCE_WORDS = 30  # average above this: "long"
VERY_LONG_SENTENCE_WORDS = 40  # sentences above this are counted
SHORT_SHARE = 0.6  # under 60% of the word limit: "short"
REPEAT_MIN_COUNT = 5
REPEAT_MIN_SHARE = 0.015  # the word is at least 1.5% of all words
COPY_SHINGLE_WORDS = 8  # a run of 8 words found in the passage counts as copied
PRECIS_RATIO = (0.25, 0.4)  # about one third of the passage
MIN_PARAGRAPHS = {"ESSAY": 5, "PRECIS": 1}
MIN_PARAGRAPHS_DEFAULT = 3
CLOSING_SIGNALS = (
    "in conclusion",
    "to conclude",
    "to sum up",
    "in summary",
    "summing up",
    "all in all",
    "in a nutshell",
    "to summarise",
    "to summarize",
    "overall",
    "therefore",
    "thus",
    "hence",
    "way forward",
)

_SENTENCE_END = re.compile(r"(?<=[.!?])[\"')\]]*\s+")
_WORD = re.compile(r"[^\W_]+(?:['’-][^\W_]+)*")

OUTLINE = {
    "ESSAY": [
        "Introduction: set the context in two or three sentences and end with a clear thesis "
        "that answers the topic.",
        "Body: three to five arguments, one per paragraph. Open each with a topic sentence and "
        "support it with facts, examples or data.",
        "Counter-argument: state the strongest opposing view fairly, then answer it.",
        "Conclusion: restate the thesis in new words and give a way forward. Add no new "
        "arguments here.",
    ],
    "PRECIS": [
        "Read the passage twice and write its central idea in one sentence.",
        "Give a short title that names that central idea.",
        "Keep to about one third of the passage's length, in your own words.",
        "Write in the third person and leave out examples, repetition and figures of speech.",
    ],
    "ANSWER": [
        "Open with one or two sentences that answer the question directly.",
        "Give each main point its own paragraph, with a fact or example to support it.",
        "Close with a short conclusion that ties the points back to the question.",
    ],
}

METHOD = (
    "Word, sentence and paragraph counts on your text. It does not judge argument quality or "
    "whether facts are correct, and it is not part of any mark."
)


def _words(text: str) -> list[str]:
    return _WORD.findall(text)


def paragraphs(text: str) -> list[str]:
    """Non-empty lines or blank-line separated blocks. A textarea answer usually separates
    paragraphs with a single line break, so every non-empty line is one paragraph."""
    return [p.strip() for p in text.splitlines() if p.strip()]


def sentences(text: str) -> list[str]:
    out: list[str] = []
    for paragraph in paragraphs(text):
        out.extend(s.strip() for s in _SENTENCE_END.split(paragraph) if s.strip())
    return out


def _check(check_id: str, label: str, value: str, status: Status, detail: str) -> dict[str, Any]:
    return {"id": check_id, "label": label, "value": value, "status": status, "detail": detail}


def _length(count: int, limit: int | None) -> dict[str, Any]:
    if not limit:
        return _check("length", "Length", f"{count} words", "info", "This question has no limit.")
    value = f"{count} of {limit} words"
    if count > limit:
        detail = f"Over the limit by {count - limit} words. Examiners may stop reading."
        return _check("length", "Length", value, "advise", detail)
    if count < SHORT_SHARE * limit:
        detail = f"Well under the {limit}-word limit. There may be room to develop your points."
        return _check("length", "Length", value, "advise", detail)
    return _check("length", "Length", value, "ok", f"Within the {limit}-word limit.")


def _paragraph_count(paras: list[str], kind: str) -> dict[str, Any]:
    count = len(paras)
    if kind == "PRECIS":
        if count <= 2:
            return _check(
                "paragraphs",
                "Paragraphs",
                str(count),
                "ok",
                "A précis is usually one paragraph (plus its title).",
            )
        return _check(
            "paragraphs",
            "Paragraphs",
            str(count),
            "advise",
            "A précis is usually one connected paragraph.",
        )
    least = MIN_PARAGRAPHS.get(kind, MIN_PARAGRAPHS_DEFAULT)
    if count >= least:
        return _check(
            "paragraphs",
            "Paragraphs",
            str(count),
            "ok",
            "Separate paragraphs make each point easy to find.",
        )
    return _check(
        "paragraphs",
        "Paragraphs",
        str(count),
        "advise",
        f"Aim for at least {least}: an opening, a paragraph per main point and a "
        "closing paragraph.",
    )


def _opening(paras: list[str]) -> dict[str, Any]:
    if len(paras) >= 2 and len(_words(paras[0])) >= 15:
        return _check(
            "introduction",
            "Introduction",
            "Found",
            "ok",
            "Your first paragraph introduces the answer. Check that it states your "
            "position (this check cannot judge that).",
        )
    return _check(
        "introduction",
        "Introduction",
        "Not found",
        "advise",
        "Start with a separate opening paragraph that answers the question directly.",
    )


def _closing(paras: list[str]) -> dict[str, Any]:
    if len(paras) < 2:
        return _check(
            "conclusion",
            "Conclusion",
            "Not found",
            "advise",
            "End with a separate closing paragraph.",
        )
    last = paras[-1].casefold()
    if any(re.search(rf"\b{re.escape(signal)}\b", last) for signal in CLOSING_SIGNALS):
        return _check(
            "conclusion", "Conclusion", "Found", "ok", "Your last paragraph reads as a conclusion."
        )
    return _check(
        "conclusion",
        "Conclusion",
        "Unclear",
        "advise",
        "Your last paragraph does not read as a conclusion. Sum up the argument there.",
    )


def _sentence_length(sents: list[str]) -> dict[str, Any]:
    lengths = [len(_words(s)) for s in sents]
    if not lengths:
        return _check("sentences", "Average sentence length", "0 words", "info", "No sentences.")
    average = round(sum(lengths) / len(lengths))
    very_long = sum(n > VERY_LONG_SENTENCE_WORDS for n in lengths)
    value = f"{average} words"
    extra = (
        f" {very_long} sentences are over {VERY_LONG_SENTENCE_WORDS} words." if very_long else ""
    )
    if average > LONG_SENTENCE_WORDS or very_long:
        detail = f"Sentences over {LONG_SENTENCE_WORDS} words are harder to follow.{extra}"
        return _check("sentences", "Average sentence length", value, "advise", detail)
    return _check(
        "sentences", "Average sentence length", value, "ok", "Sentences are a readable length."
    )


def _repetition(words: list[str]) -> dict[str, Any]:
    content = [w.casefold() for w in words if len(w) >= 4 and w.casefold() not in STOP_WORDS]
    counts = Counter(content)
    floor = max(REPEAT_MIN_COUNT, REPEAT_MIN_SHARE * len(words))
    repeated = [(w, n) for w, n in counts.most_common(3) if n >= floor]
    if not repeated:
        return _check("repetition", "Repeated words", "None", "ok", "Your wording is varied.")
    value = ", ".join(f"“{w}” ×{n}" for w, n in repeated)
    return _check(
        "repetition",
        "Repeated words",
        value,
        "advise",
        "Try varying your wording. Repeating key terms is fine when they are needed.",
    )


def _precis_checks(text: str, paras: list[str], words: list[str], passage: str) -> list[dict]:
    checks = []
    first = paras[0] if paras else ""
    has_title = len(paras) >= 2 and len(_words(first)) <= 12 and not first.endswith(".")
    checks.append(
        _check(
            "title",
            "Title",
            "Found" if has_title else "Not found",
            "ok" if has_title else "advise",
            "A short title on the first line."
            if has_title
            else "Put a short title on its own first line, without a full stop.",
        )
    )
    passage_words = len(_words(passage))
    if passage_words >= 60:
        ratio = len(words) / passage_words
        low, high = PRECIS_RATIO
        status: Status = "ok" if low <= ratio <= high else "advise"
        detail = (
            f"About {round(ratio * 100)}% of the passage ({passage_words} words). "
            "Aim for about one third."
        )
        checks.append(
            _check(
                "precis_ratio",
                "Length against the passage",
                f"{round(ratio * 100)}%",
                status,
                detail,
            )
        )
    copied = _copied_sentences(text, passage)
    checks.append(
        _check(
            "copied",
            "Sentences copied from the passage",
            str(copied),
            "advise" if copied else "ok",
            "Rewrite copied sentences in your own words."
            if copied
            else f"No run of {COPY_SHINGLE_WORDS} or more words is copied from the passage.",
        )
    )
    return checks


def _shingles(words: list[str]) -> set[tuple[str, ...]]:
    folded = [w.casefold() for w in words]
    n = COPY_SHINGLE_WORDS
    return {tuple(folded[i : i + n]) for i in range(len(folded) - n + 1)}


def _copied_sentences(text: str, passage: str) -> int:
    source = _shingles(_words(passage))
    if not source:
        return 0
    return sum(bool(_shingles(_words(s)) & source) for s in sentences(text))


def check_writing(
    text: str, question_type: str, word_limit: int | None, prompt: str | None = None
) -> dict[str, Any]:
    """The writing check for one answer: `{version, kind, word_count, word_limit, checks[],
    outline[], method}`. Each check has `status` ok, advise or info. Never a mark."""
    kind = question_type if question_type in ("ESSAY", "PRECIS") else "ANSWER"
    paras = paragraphs(text)
    words = _words(text)
    count = writing_rules.count_words(text)  # the same count M03 applies to the limit
    checks = [_length(count, word_limit), _paragraph_count(paras, question_type)]
    if kind != "PRECIS":
        checks += [_opening(paras), _closing(paras)]
    checks += [_sentence_length(sentences(text)), _repetition(words)]
    if kind == "PRECIS":
        checks += _precis_checks(text, paras, words, prompt or "")
    return {
        "version": WRITING_CHECK_VERSION,
        "kind": kind,
        "word_count": count,
        "word_limit": word_limit,
        "checks": checks,
        "outline": OUTLINE[kind],
        "method": METHOD,
    }
