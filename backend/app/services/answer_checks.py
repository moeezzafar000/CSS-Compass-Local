"""M05 input checks before semantic matching (SRS 4.9 "unsupported input", RSK-02).

Embedding similarity rewards keyword stuffing: a bare list of rubric phrases sits close to
the rubric aliases. These deterministic checks catch the obvious cases first. Each finding
names its rule, so a student or reviewer can see why the answer was not assessed.

- Blocking findings (unsupported input): the answer gets guidance only, no concept statuses.
- Notes: the answer is still matched and shown with evidence, but abstains from any index.

These are heuristics with thresholds in `CheckLimits`, tuned on fixtures, not validated.
"""

import re
from collections import Counter
from dataclasses import dataclass

from app.ai import text_windows
from app.schemas.rubrics import Concept


@dataclass(frozen=True)
class CheckLimits:
    max_chars: int = 20_000  # same cap as a rubric model answer
    # Below this many words the answer still gets feedback, but never an index.
    min_words_for_index: int = 25
    # More than this share of words in sentences without any verb: a list, not prose.
    max_verbless_share: float = 0.5
    # Repetition: distinct content words / content words, once there are enough of them.
    min_distinct_ratio: float = 0.4
    min_content_words_for_ratio: int = 20
    # Stuffing: share of content words that are words from the rubric's aliases.
    max_rubric_word_share: float = 0.65
    min_content_words_for_share: int = 15
    # The same sentence written more than this many times.
    max_sentence_repeats: int = 2


@dataclass(frozen=True)
class Finding:
    code: str
    detail: str


def _rubric_words(concepts: list[Concept]) -> set[str]:
    nlp = text_windows.get_nlp()
    stop = nlp.Defaults.stop_words
    words: set[str] = set()
    for concept in concepts:
        for phrase in concept.aliases:
            # A sentence-length example is a retrieval target, not a bag of keywords.
            if len(phrase.split()) > 6 and phrase.rstrip().endswith((".", "!", "?")):
                continue
            for piece in phrase.lower().replace("-", " ").split():
                word = piece.strip(".,;:()'\"")
                if word.isalpha() and word not in stop:
                    words.add(word)
    return words


def check(
    text: str,
    answer: text_windows.AnalysedAnswer | None,
    concepts: list[Concept],
    limits: CheckLimits,
) -> tuple[list[Finding], list[Finding]]:
    """Return (blocking findings, notes). `answer` is None only for a blank text."""
    if answer is None or not answer.sentences:
        return [Finding("empty", "The answer is blank.")], []
    if len(text) > limits.max_chars:
        return [
            Finding("too_long", f"The answer is longer than {limits.max_chars} characters.")
        ], []

    letters = [c for c in text if c.isalpha()]
    if letters and sum("\u0600" <= c <= "\u06ff" for c in letters) > len(letters) / 2:
        return [
            Finding(
                "unsupported_script",
                "English prose only. Your answer is saved. You can request human review.",
            )
        ], []
    blocking: list[Finding] = []
    words = answer.word_count
    # The small English tagger can parse a numbered subject and its verb as
    # proper nouns ("Article 142 allocates ..."). Require an explicit predicate.
    numbered_clause = re.compile(
        r"\b(?:article|section|clause|rule|schedule)\s+\d+[a-z]?\s+"
        r"(?:allocates|defines|provides|states|requires|establishes|addresses|assigns|permits|prohibits)\s+\w+",
        re.I,
    )
    verbless = sum(s.word_count for s in answer.sentences
                   if not s.has_verb and not numbered_clause.search(s.text))
    if words and verbless / words > limits.max_verbless_share:
        blocking.append(
            Finding("not_prose", "Most of the answer is phrases without verbs (a keyword list).")
        )

    # spaCy splits "self-determination" at the hyphen, like `_rubric_words` does.
    content = list(answer.content_words)
    if len(content) >= limits.min_content_words_for_ratio:
        ratio = len(set(content)) / len(content)
        if ratio < limits.min_distinct_ratio:
            blocking.append(Finding("repetitive", "The answer repeats the same words heavily."))

    sentence_counts = Counter(" ".join(s.text.lower().split()) for s in answer.sentences)
    if sentence_counts and max(sentence_counts.values()) > limits.max_sentence_repeats:
        blocking.append(Finding("repeated_sentences", "The same sentence is repeated."))

    if len(content) >= limits.min_content_words_for_share:
        rubric_words = _rubric_words(concepts)
        share = sum(word in rubric_words for word in content) / len(content)
        if share > limits.max_rubric_word_share:
            blocking.append(
                Finding(
                    "keyword_stuffing",
                    "Most of the answer's key words are the rubric's own phrases with "
                    "little explanation.",
                )
            )

    notes: list[Finding] = []
    if not blocking and words < limits.min_words_for_index:
        notes.append(
            Finding(
                "short_answer",
                f"Answers under {limits.min_words_for_index} words get "
                "feedback but no coverage index.",
            )
        )
    return blocking, notes
