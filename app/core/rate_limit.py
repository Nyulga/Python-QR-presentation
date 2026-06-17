"""Limiteur simple en memoire pour les actions sensibles.

Il protege surtout les tentatives de connexion. Pour un deploiement multi-
processus, remplacer cette classe par un backend Redis garde la meme interface.
"""

from collections import defaultdict, deque
from threading import RLock
from time import monotonic


class RateLimiter:
    def __init__(self, max_attempts: int, window_seconds: int, max_keys: int = 5000) -> None:
        self.max_attempts = max_attempts
        self.window_seconds = window_seconds
        self.max_keys = max(100, int(max_keys or 5000))
        self._events: dict[str, deque[float]] = defaultdict(deque)
        self._last_prune = 0.0
        self._lock = RLock()

    def allow(self, key: str) -> bool:
        with self._lock:
            now = monotonic()
            self._prune(now)
            events = self._events[key]

            while events and now - events[0] > self.window_seconds:
                events.popleft()

            if len(events) >= self.max_attempts:
                return False

            events.append(now)
            return True

    def _prune(self, now: float) -> None:
        if len(self._events) < self.max_keys and now - self._last_prune < self.window_seconds:
            return
        self._last_prune = now
        expired = [
            key
            for key, events in self._events.items()
            if not events or now - events[-1] > self.window_seconds
        ]
        for key in expired:
            self._events.pop(key, None)
        if len(self._events) <= self.max_keys:
            return
        oldest = sorted(
            self._events,
            key=lambda item: self._events[item][-1] if self._events[item] else 0,
        )
        for key in oldest[: len(self._events) - self.max_keys]:
            self._events.pop(key, None)
