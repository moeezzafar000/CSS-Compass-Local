"""The two topic scores compared in the M04 recency check (D50), and what each recommends.

`M04-R1` is the app's own rule, called through `services/evidence.py`. `X1` differs only in the
topic score: recency-weighted add-one smoothing over the latest result per distinct question.
Both then go through the app's own `candidates`, `rank_resources` and `select`, so the label
thresholds, the STRONG exclusion, the n >= 3 rule, the resource rank and the 5 / 2-per-topic
selection are identical. Nothing here touches the database or changes app behaviour.
"""

from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass

from app.schemas.recommendations import MethodGroup
from app.services import evidence, recommendations
from app.services.evidence import ScoredItem, TopicIndicator
from app.services.recommendations import Candidate, Ranked

BASELINE = "M04-R1"
CANDIDATE = "X1"
HALF_LIVES = (1, 2, 3, 5, 8)  # in questions
WINDOWS: tuple[int | None, ...] = (5, None)  # None: every distinct question


@dataclass(frozen=True)
class Setting:
    half_life: float
    window: int | None

    @property
    def name(self) -> str:
        return f"h={self.half_life:g},window={self.window or 'all'}"


GRID = tuple(Setting(h, w) for h in HALF_LIVES for w in WINDOWS)


def weighted_score(xs_newest_first: Sequence[float], half_life: float) -> float | None:
    """s = (1 + sum w x) / (2 + sum w), w = 0.5 ** (k / h), k = 0 for the newest question."""
    if not xs_newest_first:
        return None
    weights = [0.5 ** (k / half_life) for k in range(len(xs_newest_first))]
    return (1 + sum(w * x for w, x in zip(weights, xs_newest_first, strict=True))) / (
        2 + sum(weights)
    )


def recency_indicator(
    topic: str, method: MethodGroup, items: Iterable[ScoredItem], setting: Setting
) -> TopicIndicator:
    """Same shape and same n, label and s_rank rules as `evidence.indicator`; only s differs."""
    everything = evidence.retain_latest(items, window=10**9)  # latest per question, newest first
    kept = tuple(everything if setting.window is None else everything[: setting.window])
    s = weighted_score([item.x for item in kept], setting.half_life)
    n = len(kept)
    return TopicIndicator(topic, method, n, s, evidence.classify(s, n), evidence.s_rank(s, n), kept)


def recency_indicators(
    items: Iterable[ScoredItem], setting: Setting
) -> dict[str, list[TopicIndicator]]:
    """`evidence.topic_indicators` with the recency score."""
    groups: dict[tuple[str, MethodGroup], list[ScoredItem]] = defaultdict(list)
    for item in items:
        for topic in set(item.topic_ids):
            groups[(topic, item.method)].append(item)
    result: dict[str, list[TopicIndicator]] = defaultdict(list)
    for (topic, method), grouped in sorted(groups.items()):
        result[topic].append(recency_indicator(topic, method, grouped, setting))
    return dict(result)


@dataclass(frozen=True)
class Recommendation:
    next_action: str | None  # topic id; None when every topic is STRONG
    listed: tuple[Ranked, ...]  # the selected resources, highest rank first


def next_action(found: Mapping[str, Candidate], syllabus: Sequence[str]) -> str | None:
    """The rule of `recommendations.neediest_topic`: lowest s_rank, ties in syllabus order."""
    if not found:
        return None
    order = {topic: position for position, topic in enumerate(syllabus)}
    return min(found.values(), key=lambda c: (c.indicator.s_rank, order[c.topic_id])).topic_id


def recommend(
    indicators: Mapping[str, Sequence[TopicIndicator]],
    syllabus: Sequence[str],
    subject_id: str,
    resources: Iterable[Mapping],
    opened: set[str] | frozenset[str],
) -> Recommendation:
    topic_subjects = {topic: subject_id for topic in syllabus}
    found = recommendations.candidates(topic_subjects, indicators, None)
    ranked = recommendations.rank_resources(resources, found, set(opened))
    return Recommendation(next_action(found, syllabus), tuple(recommendations.select(ranked)))


def baseline_indicators(items: Iterable[ScoredItem]) -> dict[str, list[TopicIndicator]]:
    return evidence.topic_indicators(items)
