"""FastAPI application entrypoint for the BLOCKTRACE AI modular monolith."""

import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from apps.api.app.api.routes.health import router as health_router
from apps.api.app.core.config import get_settings
from apps.api.app.core.logging import configure_logging
from apps.api.app.core.redis import redis_manager
from apps.api.app.db.session import db_manager
from apps.api.app.modules.auth.router import router as auth_router
from apps.api.app.modules.blockchain.router import router as blockchain_router
from apps.api.app.modules.intake.router import router as intake_router
from apps.api.app.modules.intelligence.router import router as intelligence_router
from apps.api.app.modules.investigations.router import router as investigations_router
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    """Initialize shared infrastructure on startup and close cleanly on shutdown."""
    settings = get_settings()
    try:
        db_manager.initialize(settings)
        redis_manager.initialize(settings)
        yield
    finally:
        await redis_manager.close()
        await db_manager.dispose()


def create_app() -> FastAPI:
    """Application factory enabling clean configuration in tests and runtime."""
    settings = get_settings()
    configure_logging(settings.log_level)

    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "BLOCKTRACE AI modular monolith API (SIH26183): authentication, "
            "investigations, victim intelligence intake, and blockchain provider integration."
        ),
        docs_url="/docs" if settings.app_env != "production" else None,
        redoc_url="/redoc" if settings.app_env != "production" else None,
        lifespan=lifespan,
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "X-Request-ID", settings.csrf_header_name],
    )

    @application.middleware("http")
    async def attach_request_id(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        request_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
        response = await call_next(request)
        response.headers["X-Request-ID"] = request_id
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=()"
        return response

    application.include_router(health_router)
    application.include_router(auth_router)
    application.include_router(blockchain_router)
    application.include_router(investigations_router)
    application.include_router(intake_router)
    application.include_router(intelligence_router)
    return application


app = create_app()
