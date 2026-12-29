"""Lightweight sliding-window rate limiter for login brute-force protection.

Temporary single-process limitation:
- Stores attempt timestamps in memory for the current API worker process.
- Multi-worker / production deployments should migrate this backing store to
  Redis once live Redis infrastructure is provisioned.
"""

import time
from collections import defaultdict, deque


class LoginRateLimiter:
    """Per-key sliding-window rate limiter."""

    def __init__(self) -> None:
        self._attempts: dict[str, deque[float]] = defaultdict(deque)

    def _prune(self, bucket: deque[float], window_seconds: int, now: float) -> None:
        cutoff = now - window_seconds
        while bucket and bucket[0] <= cutoff:
            bucket.popleft()

    def is_limited(self, key: str, max_attempts: int, window_seconds: int) -> bool:
        now = time.monotonic()
        bucket = self._attempts[key]
        self._prune(bucket, window_seconds, now)
        return len(bucket) >= max_attempts

    def record_failure(self, key: str, window_seconds: int) -> None:
        now = time.monotonic()
        bucket = self._attempts[key]
        self._prune(bucket, window_seconds, now)
        bucket.append(now)

    def clear(self, key: str) -> None:
        self._attempts.pop(key, None)

    def reset_all(self) -> None:
        self._attempts.clear()


login_rate_limiter = LoginRateLimiter()
