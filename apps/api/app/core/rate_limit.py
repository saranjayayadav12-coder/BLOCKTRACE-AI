"""Login rate limiter supporting Redis-backed distributed enforcement and local fallback.

Behavior:
- When `REDIS_ENABLED=true` and `redis_manager.is_initialized`, uses an atomic
  Redis sorted-set sliding window (`ZREMRANGEBYSCORE`/`ZCARD`/`ZADD`/`EXPIRE`)
  so limits are shared across multiple API workers.
- In `production` (`APP_ENV=production`), Redis unavailability or an uninitialized
  client while `REDIS_ENABLED=true` fails closed by raising
  `RateLimitUnavailableError` (mapped to HTTP 503). It NEVER silently falls back
  to process-local memory in production.
- In non-production environments (`development`/`test`/`staging`), when
  `REDIS_ENABLED=false` (local single-process dev) or Redis is temporarily
  unreachable, logs a WARNING and falls back to the local in-memory window.
  Local fallback does NOT provide distributed enforcement.
"""

import logging
import time
from collections import defaultdict, deque

from apps.api.app.core.config import get_settings
from apps.api.app.core.redis import redis_manager
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class RateLimitUnavailableError(RuntimeError):
    """Raised in production when distributed Redis rate limiting is unreachable."""


class LoginRateLimiter:
    """Per-key sliding-window rate limiter with optional Redis backing."""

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

    async def is_limited_async(self, key: str, max_attempts: int, window_seconds: int) -> bool:
        """Check limit using Redis when available; fail closed in production."""
        settings = get_settings()
        if redis_manager.is_enabled and not redis_manager.is_initialized:
            if settings.app_env == "production":
                logger.error("rate_limit_redis=uninitialized mode=fail_closed")
                raise RateLimitUnavailableError(
                    "Authentication rate-limiting service is temporarily unavailable."
                )
            logger.warning("rate_limit_redis=uninitialized fallback=memory")
            return self.is_limited(key, max_attempts, window_seconds)
        if redis_manager.is_enabled and redis_manager.is_initialized:
            redis_key = f"bt:ratelimit:login:{key}"
            now_ms = int(time.time() * 1000)
            cutoff_ms = now_ms - (window_seconds * 1000)
            try:
                client = redis_manager.client
                async with client.pipeline(transaction=True) as pipe:
                    pipe.zremrangebyscore(redis_key, 0, cutoff_ms)
                    pipe.zcard(redis_key)
                    results = await pipe.execute()
                return int(results[1]) >= max_attempts
            except (RedisError, OSError, TimeoutError, RuntimeError) as exc:
                if settings.app_env == "production":
                    logger.error(
                        "rate_limit_redis=unavailable mode=fail_closed error_type=%s",
                        type(exc).__name__,
                    )
                    raise RateLimitUnavailableError(
                        "Authentication rate-limiting service is temporarily unavailable."
                    ) from exc
                logger.warning(
                    "rate_limit_redis=unavailable fallback=memory error_type=%s",
                    type(exc).__name__,
                )
        return self.is_limited(key, max_attempts, window_seconds)

    async def record_failure_async(self, key: str, window_seconds: int) -> None:
        """Record a failed login attempt in Redis; fail closed in production."""
        settings = get_settings()
        if redis_manager.is_enabled and not redis_manager.is_initialized:
            if settings.app_env == "production":
                logger.error("rate_limit_redis=uninitialized mode=fail_closed")
                raise RateLimitUnavailableError(
                    "Authentication rate-limiting service is temporarily unavailable."
                )
            logger.warning("rate_limit_redis=uninitialized fallback=memory")
            self.record_failure(key, window_seconds)
            return
        if redis_manager.is_enabled and redis_manager.is_initialized:
            redis_key = f"bt:ratelimit:login:{key}"
            now_ms = int(time.time() * 1000)
            cutoff_ms = now_ms - (window_seconds * 1000)
            try:
                client = redis_manager.client
                async with client.pipeline(transaction=True) as pipe:
                    pipe.zremrangebyscore(redis_key, 0, cutoff_ms)
                    pipe.zadd(redis_key, {f"{now_ms}:{time.monotonic_ns()}": now_ms})
                    pipe.expire(redis_key, window_seconds)
                    await pipe.execute()
                return
            except (RedisError, OSError, TimeoutError, RuntimeError) as exc:
                if settings.app_env == "production":
                    logger.error(
                        "rate_limit_redis=unavailable mode=fail_closed error_type=%s",
                        type(exc).__name__,
                    )
                    raise RateLimitUnavailableError(
                        "Authentication rate-limiting service is temporarily unavailable."
                    ) from exc
                logger.warning(
                    "rate_limit_redis=unavailable fallback=memory error_type=%s",
                    type(exc).__name__,
                )
        self.record_failure(key, window_seconds)

    async def clear_async(self, key: str) -> None:
        """Clear failed attempts after successful authentication."""
        self.clear(key)
        if redis_manager.is_enabled and redis_manager.is_initialized:
            redis_key = f"bt:ratelimit:login:{key}"
            try:
                await redis_manager.client.delete(redis_key)
            except (RedisError, OSError, TimeoutError, RuntimeError) as exc:
                logger.warning(
                    "rate_limit_redis_clear=failed error_type=%s",
                    type(exc).__name__,
                )


login_rate_limiter = LoginRateLimiter()
