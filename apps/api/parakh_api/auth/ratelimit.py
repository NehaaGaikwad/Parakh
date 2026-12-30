"""In-process sliding-window rate limiter.

Per-process state: with several API instances each keeps its own counters, so the
effective limit is multiplied. Replace with a shared store before horizontal scaling.
"""

from __future__ import annotations

import time
from collections import deque
from collections.abc import Callable
from threading import Lock


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic, max_keys: int = 10_000) -> None:
        self._clock = clock
        self._hits: dict[str, deque[float]] = {}
        self._lock = Lock()
        self._max_keys = max_keys

    def allow(self, key: str, *, limit: int, window_seconds: float = 60.0) -> bool:
        now = self._clock()
        with self._lock:
            if len(self._hits) > self._max_keys:
                self._evict(now, window_seconds)
            hits = self._hits.setdefault(key, deque())
            while hits and now - hits[0] >= window_seconds:
                hits.popleft()
            if len(hits) >= limit:
                return False
            hits.append(now)
            return True

    def forget(self, key: str) -> None:
        """Drop a key's history (used when an account is erased, so no per-user state lingers)."""
        with self._lock:
            self._hits.pop(key, None)

    def _evict(self, now: float, window_seconds: float) -> None:
        for key in [k for k, v in self._hits.items() if not v or now - v[-1] >= window_seconds]:
            del self._hits[key]
