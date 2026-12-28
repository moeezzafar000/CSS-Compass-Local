"""BM25 baseline for the M08 comparison, ported from the D21 kit's `retrieval.py` (D11 helper).

Same formula as the kit: Robertson term saturation with k1 = 1.5, b = 0.75 and the positive
IDF `log(1 + (N - df + 0.5) / (df + 0.5))`, computed over the filtered candidate pool only.
Tokens are runs of letters or digits, case-folded. A unit with no shared term (score 0) is
never returned, and ties are broken by resource key so the order is repeatable.

Units can be whole notes (the kit's original) or the application's own chunks, scored like
MiniLM by each resource's best chunk.
"""

import math
import re
from collections import Counter
from collections.abc import Mapping, Sequence

K1 = 1.5
B = 0.75
TOKEN = re.compile(r"[^\W_]+")


def tokens(text: str) -> list[str]:
    return TOKEN.findall(text.casefold())


def scores(query: str, units: Sequence[str]) -> list[float]:
    """BM25 score of `query` against each unit, with IDF over `units` only."""
    counts = [Counter(tokens(u)) for u in units]
    if not counts:
        return []
    lengths = [sum(c.values()) for c in counts]
    average = sum(lengths) / len(lengths) or 1.0
    terms = sorted(set(tokens(query)))
    df = {t: sum(t in c for c in counts) for t in terms}
    out = []
    for c, length in zip(counts, lengths, strict=True):
        total = 0.0
        for term in terms:
            tf = c[term]
            if not tf:
                continue
            idf = math.log(1 + (len(counts) - df[term] + 0.5) / (df[term] + 0.5))
            total += idf * tf * (K1 + 1) / (tf + K1 * (1 - B + B * length / average))
        out.append(total)
    return out


def rank(query: str, units: Mapping[str, Sequence[str]], limit: int = 5) -> list[tuple[str, float]]:
    """Best unit per resource key, highest first, scores above 0 only, at most `limit`.

    `units` maps a resource key to its texts (one note body, or its chunks).
    """
    flat = [(key, text) for key, texts in units.items() for text in texts]
    best: dict[str, float] = {}
    for (key, _), score in zip(flat, scores(query, [t for _, t in flat]), strict=True):
        best[key] = max(score, best.get(key, 0.0))
    ranked = sorted(((k, s) for k, s in best.items() if s > 0), key=lambda x: (-x[1], x[0]))
    return ranked[:limit]
