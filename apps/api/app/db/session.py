"""Asynchronous PostgreSQL integration using SQLAlchemy 2.x.

Design notes:
- Uses `postgresql+psycopg://` (psycopg3 async) so one driver serves both FastAPI
  async runtime and Alembic migrations.
- Connection pool parameters are centralized in Settings.
- Never logs or leaks DATABASE_URL credentials in exception messages.
"""

import logging
from collections.abc import AsyncGenerator

from apps.api.app.core.config import Settings
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.ext.asyncio import (
    AsyncEngine,
    AsyncSession,
    async_sessionmaker,
    create_async_engine,
)

logger = logging.getLogger(__name__)


class DatabaseNotConfiguredError(RuntimeError):
    """Raised when database operations are requested without DATABASE_URL."""


class DatabaseManager:
    """Owns the async SQLAlchemy engine and session factory lifecycle."""

    def __init__(self) -> None:
        self._engine: AsyncEngine | None = None
        self._session_factory: async_sessionmaker[AsyncSession] | None = None

    @property
    def is_initialized(self) -> bool:
        return self._engine is not None and self._session_factory is not None

    def initialize(self, settings: Settings) -> None:
        """Create the async engine and session factory if DATABASE_URL is set."""
        if not settings.database_configured or settings.database_url is None:
            logger.info("database_init=skipped reason=DATABASE_URL_not_configured")
            return

        url = settings.database_url.get_secret_value()
        engine_kwargs: dict[str, object] = {
            "pool_pre_ping": True,
            "future": True,
        }
        # SQLite (if ever used explicitly in tests) does not support QueuePool size args.
        if not url.startswith("sqlite"):
            engine_kwargs["pool_size"] = settings.database_pool_size
            engine_kwargs["max_overflow"] = settings.database_max_overflow
            engine_kwargs["pool_timeout"] = settings.database_pool_timeout

        self._engine = create_async_engine(url, **engine_kwargs)
        self._session_factory = async_sessionmaker(
            bind=self._engine,
            class_=AsyncSession,
            expire_on_commit=False,
            autoflush=False,
        )
        logger.info("database_init=ok")

    async def dispose(self) -> None:
        """Gracefully close all pooled database connections."""
        if self._engine is not None:
            await self._engine.dispose()
            self._engine = None
            self._session_factory = None
            logger.info("database_dispose=ok")

    async def verify_connection(self) -> tuple[bool, str]:
        """Execute a lightweight connectivity check without exposing credentials."""
        if self._engine is None:
            return False, "Database engine is not initialized."
        try:
            async with self._engine.connect() as conn:
                await conn.execute(text("SELECT 1"))
            return True, "PostgreSQL connection verified."
        except (SQLAlchemyError, OSError) as exc:
            logger.warning("database_check=failed error_type=%s", type(exc).__name__)
            return False, f"PostgreSQL connection failed ({type(exc).__name__})."

    async def session(self) -> AsyncGenerator[AsyncSession, None]:
        """Yield a managed async session with automatic rollback on failure."""
        if self._session_factory is None:
            raise DatabaseNotConfiguredError(
                "DATABASE_URL is not configured or database engine is not initialized."
            )
        async with self._session_factory() as db_session:
            try:
                yield db_session
                if db_session.in_transaction():
                    await db_session.commit()
            except Exception:
                if db_session.in_transaction():
                    await db_session.rollback()
                raise


db_manager = DatabaseManager()


async def get_db_session() -> AsyncGenerator[AsyncSession, None]:
    """FastAPI dependency yielding a transactional AsyncSession."""
    async for session in db_manager.session():
        yield session
