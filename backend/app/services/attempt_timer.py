"""The server-side quiz timer (M03). The browser clock is never trusted.

Time allowed follows the CSS paper pace: a 100-mark written paper takes 3 hours (1.8 minutes
per mark) and the MCQ part runs at about 1.5 minutes per mark. The total is rounded up to
whole minutes and capped at one 3-hour paper.
"""

import math
from datetime import datetime
from typing import Any

MINUTES_PER_MARK = {"MCQ": 1.5}
DEFAULT_MINUTES_PER_MARK = 1.8
MAX_MINUTES = 180
# There is no late-save grace (SRS FR-015, BR-06, issue 42): a save is accepted only while
# `deadline > now` on the server clock. The quiz screen sends pending answers early instead.


def time_limit_minutes(snapshots: list[dict[str, Any]]) -> int:
    minutes = sum(
        MINUTES_PER_MARK.get(s["type"], DEFAULT_MINUTES_PER_MARK) * s["max_mark"] for s in snapshots
    )
    return max(1, min(MAX_MINUTES, math.ceil(minutes)))


def is_past_deadline(attempt: dict[str, Any], now: datetime) -> bool:
    """True from the deadline itself on: Algorithm 5.1 step 04 saves only while deadline > now."""
    deadline = attempt.get("deadline")
    return deadline is not None and now >= deadline
