"""A small in-memory sliding-window rate limiter, one window per client."""
import time
from collections import deque
from collections.abc import Callable
from math import ceil


class RateLimiter:
    def __init__(self, window: float = 60.0, max_clients: int = 10_000, clock: Callable[[], float] = time.monotonic):
        self.window = window
        self.max_clients = max_clients
        self.clock = clock
        self.hits: dict[str, deque[float]] = {}

    def check(self, client: str, limit: int) -> int:
        """Record a request. Returns 0 if it is allowed, else the seconds to wait."""
        now = self.clock()
        if client not in self.hits and len(self.hits) >= self.max_clients:
            self._drop_idle(now)
        hits = self.hits.setdefault(client, deque())
        while hits and now - hits[0] >= self.window:
            hits.popleft()
        if len(hits) >= limit:
            return max(1, ceil(self.window - (now - hits[0]))) if hits else ceil(self.window)
        hits.append(now)
        return 0

    def _drop_idle(self, now: float) -> None:
        self.hits = {c: h for c, h in self.hits.items() if h and now - h[-1] < self.window}
