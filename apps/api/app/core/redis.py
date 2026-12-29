"""Reusable asynchronous Redis client lifecycle manager.

Design notes:
- Optional during local development when REDIS_ENABLED=false.
- Never reports Redis as healthy unless an actual PING succeeds.
- Never logs or leaks REDIS_URL credentials in exception messages.
"""

import logging

import redis.asyncio as aioredis
from apps.api.app.core.config import Settings
from redis.exceptions import RedisError

logger = logging.getLogger(__name__)


class RedisManager:
    """Owns the async Redis client lifecycle."""

    def __init__(self) -> None:
        self._client: aioredis.Redis | None = None
        self._enabled: bool = False

    @property
    def is_enabled(self) -> bool:
        return self._enabled

    @property
    def is_initialized(self) -> bool:
        return self._client is not None

    @property
    def client(self) -> aioredis.Redis:
        if self._client is None:
            raise RuntimeError("Redis client is not initialized or disabled.")
        return self._client

    def initialize(self, settings: Settings) -> None:
        """Create the async Redis client if enabled and configured."""
        self._enabled = settings.redis_enabled
        if not settings.redis_enabled:
            logger.info("redis_init=skipped reason=REDIS_ENABLED_false")
            return
        if not settings.redis_configured or settings.redis_url is None:
            logger.warning("redis_init=skipped reason=REDIS_URL_not_configured")
            return

        self._client = aioredis.from_url(  # type: ignore[no-untyped-call]
            settings.redis_url.get_secret_value(),
            socket_connect_timeout=settings.redis_connect_timeout,
            socket_timeout=settings.redis_connect_timeout,
            health_check_interval=30,
            decode_responses=True,
        )
        logger.info("redis_init=ok")

    async def verify_connection(self) -> tuple[bool, str]:
        """Execute an actual Redis PING check without leaking credentials."""
        if not self._enabled:
            return False, "Redis is disabled (optional)."
        if self._client is None:
            return False, "Redis client is not initialized."
        try:
            pong = await self._client.ping()
            if pong is True:
                return True, "Redis connection verified."
            return False, "Redis PING returned unexpected response."
        except (RedisError, OSError, TimeoutError) as exc:
            logger.warning("redis_check=failed error_type=%s", type(exc).__name__)
            return False, f"Redis connection failed ({type(exc).__name__})."

    async def close(self) -> None:
        """Gracefully close Redis client connections."""
        if self._client is not None:
            await self._client.aclose()
            self._client = None
            logger.info("redis_close=ok")


redis_manager = RedisManager()
