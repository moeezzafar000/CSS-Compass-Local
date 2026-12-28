"""In-memory sliding-window limiter. Single-process only: counters reset on restart."""

import math
import threading
import time
from collections import deque
from collections.abc import Callable, Hashable

_SWEEP_ABOVE = 10_000


class SlidingWindowLimiter:
    def __init__(
        self, limit: int, window_seconds: int, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.limit = limit
        self.window = window_seconds
        self._clock = clock
        self._hits: dict[Hashable, deque[float]] = {}
        self._lock = threading.Lock()

    def acquire(self, key: Hashable) -> int | None:
        """Count one hit. Return None if allowed, else the seconds to wait.

        Checking and counting happen under one lock, so parallel requests cannot slip past.
        """
        with self._lock:
            now = self._clock()
            if len(self._hits) > _SWEEP_ABOVE:
                self._sweep(now)
            hits = self._hits.setdefault(key, deque())
            while hits and hits[0] <= now - self.window:
                hits.popleft()
            if len(hits) >= self.limit:
                return max(1, math.ceil(hits[0] + self.window - now))
            hits.append(now)
            return None

    def reset(self, key: Hashable) -> None:
        with self._lock:
            self._hits.pop(key, None)

    def clear(self) -> None:
        with self._lock:
            self._hits.clear()

    def _sweep(self, now: float) -> None:
        stale = [k for k, h in self._hits.items() if not h or h[-1] <= now - self.window]
        for key in stale:
            del self._hits[key]
