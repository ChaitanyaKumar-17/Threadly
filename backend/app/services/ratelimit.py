"""Simple in-memory sliding-window rate limiter for graph run/resume endpoints."""

import time
from collections import defaultdict, deque


class SlidingWindowRateLimiter:
    """Thread-safe-enough single-process sliding-window rate limiter."""

    def __init__(self, max_requests: int = 60, window_seconds: int = 60) -> None:
        self.max_requests = max_requests
        self.window_seconds = window_seconds
        self._hits: dict[str, deque[float]] = defaultdict(deque)

    def check_and_record(self, key: str) -> bool:
        """Return True if allowed (and record hit), False if rate limit exceeded."""
        now = time.monotonic()
        cutoff = now - self.window_seconds
        bucket = self._hits[key]
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()
        if len(bucket) >= self.max_requests:
            return False
        bucket.append(now)
        return True
