"""Versioned formative scores. Never infer subject correctness from cosine similarity."""
import re
from typing import Any

import numpy as np

from app.ai import text_windows
from app.ai.encoder import get_encoder
from app.services import answer_checks


def bounded(maximum: float, fraction: float) -> float:
    return min(maximum, round(maximum * max(0.0, min(1.0, fraction)), 1))


def rubric_score(result, maximum: float) -> tuple[float, list[str]]:
    points = result.concepts
    weight = sum(c.weight for c in points)
    if weight <= 0:
        raise ValueError("No positive rubric weights")
    matched = [c for c in points if c.status == "detected" and not c.caution_rule_ids]
    earned = sum(c.weight for c in matched)
    return bounded(maximum, earned / weight), [
        f"Weighted rubric · {len(matched)} of {len(points)} points supported "
        f"({100 * earned / weight:.0f}% of the available weight).",
        "Only supported points earn credit. Uncertain or conflicting claims earn no credit.",
    ]


def _terms(text: str) -> list[str]:
    return re.findall(r"\w+", text.casefold())


def _copied(text: str, prompt: str) -> bool:
    terms = _terms(text)
    source = _terms(prompt)
    return not terms or " ".join(terms) in " ".join(source) or (
        len(terms) >= 6 and len(set(terms) - set(source)) < 2
    )


def open_response(item: dict[str, Any], text: str, prompt: str) -> dict[str, Any]:
    """Score writing against the actual question when there is no reference rubric.

    Each prompt part gets equal weight. Use distinct, on-topic clauses for development
    and give no bonus for sheer length, repeated answers or repeating the prompt.
    """
    if not prompt.strip():
        raise ValueError("Missing question")
    maximum = float(item["max_mark"])

    def zero(reason):
        return {**item, "mark": 0.0, "item_status": "WRITING_ESTIMATE",
                "feedback": [reason], "method": "PROMPT_ESTIMATE"}

    if _copied(text, prompt):
        return zero("Answer in your own words. Include a reason or an example.")
    answer = text_windows.analyse(text)
    blocked, _ = answer_checks.check(text, answer, [], answer_checks.CheckLimits())
    if blocked:
        return zero(blocked[0].detail)
    encoder = get_encoder()

    def chunks(value):
        if encoder.count_tokens(value) <= min(180, encoder.max_tokens - 2):
            return [value.strip()] if value.strip() else []
        return [w.encoder_text for w in text_windows.build_windows(
            text_windows.analyse(value), encoder.count_tokens, min(180, encoder.max_tokens - 2), 0
        ) if w.encoder_text]

    parts = re.split(r"\([a-h]\)\s*", prompt, flags=re.I)
    tasks = parts[1:] if len(parts) > 2 else [prompt]
    targets = [piece for task in tasks for piece in chunks(task)]
    sentences = []
    for sentence in answer.sentences:
        if sentence.has_verb and not _copied(sentence.text, prompt):
            sentences.extend(chunks(sentence.text))
    if not sentences or not targets:
        return zero("State your own answer in complete sentences and connect it to the question.")
    vectors = encoder.encode(targets + sentences)
    anchors, body = vectors[:len(targets)], vectors[len(targets):]
    scores = anchors @ body.T
    relevance = float(np.clip((scores.max(axis=1) - 0.22) / 0.45, 0, 1).mean())
    if not np.isfinite(relevance):
        raise ValueError("Invalid model output")
    distinct = []
    for i, score in enumerate(scores.max(axis=0)):
        if score >= 0.32 and not any(body[i] @ body[j] > 0.90 for j in distinct):
            distinct.append(i)
    if not distinct:
        return zero("No clear connection found. Address the main concept and explain one effect.")
    relevant = " ".join(sentences[i] for i in distinct)
    reasoning = bool(re.search(
        r"\b(because|since|therefore|thus|whereas|although|however|consequently|"
        r"leads? to|results? in|causes?|so that|by contrast|as a result|enables?|reduces?)\b",
        relevant, re.I))
    example = bool(re.search(
        r"\b(for example|for instance|such as|including|illustrated by|in practice|"
        r"article \d+|(?:19|20)\d{2})\b|\d+(?:\.\d+)?%", relevant, re.I))
    development = min(1.0, len(distinct) / max(3, len(tasks)))
    focus = len(distinct) / len(sentences)
    # Supporting signals cannot compensate for an unrelated answer.
    fraction = relevance * (0.45 + 0.25 * development + 0.15 * reasoning + 0.15 * example)
    fraction *= 0.5 + 0.5 * focus
    # A restatement or a single unsupported assertion cannot earn a high score.
    if len(distinct) == 1 and not (reasoning or example):
        fraction = min(fraction, 0.25)
    # Reserve top marks for subject-specific evidence checked against a rubric.
    fraction = min(fraction, 0.8)
    advice = ("Explain why your evidence supports the claim." if not reasoning else
              "Add a specific example or a figure and explain its significance." if not example else
              "Cover each part with a distinct supporting point." if development < 1 else
              "Check each fact against a source and address a possible counterargument.")
    return {**item, "method": "PROMPT_ESTIMATE", "item_status": "WRITING_ESTIMATE",
            "mark": bounded(maximum, fraction),
            "feedback": [
                f"Prompt relevance · {len(distinct)} relevant {'sentence' if len(distinct) == 1 else 'sentences'} found. "
                f"Reasoning cue: {'yes' if reasoning else 'no'}. Example cue: {'yes' if example else 'no'}.",
                advice,
                "This estimate measures writing and relevance. Without a reference answer, credit is capped at 80%. Verify the facts separately.",
            ]}
