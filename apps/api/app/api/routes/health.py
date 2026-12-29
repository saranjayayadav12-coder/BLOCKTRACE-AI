"""Health and readiness endpoints.

Honesty contract:
- /health confirms only that the API process is alive.
- /ready executes actual dependency connectivity checks and returns HTTP 503
  whenever a required dependency is unconfigured or unavailable.
- Never exposes credentials, secrets, or connection strings.
"""

import asyncio
from datetime import UTC, datetime
from typing import Literal

from apps.api.app.core.config import get_settings
from apps.api.app.core.redis import redis_manager
from apps.api.app.db.session import db_manager
from fastapi import APIRouter, Response, status
from pydantic import BaseModel
from services.evidence.storage import S3StorageClient, StorageConfig, StorageNotConfiguredError

router = APIRouter(tags=["system"])


class DependencyCheck(BaseModel):
    status: Literal["ok", "disabled", "unconfigured", "unavailable"]
    required: bool
    detail: str


class HealthResponse(BaseModel):
    status: Literal["ok"]
    service: str
    version: str
    environment: str
    timestamp: str


class ReadinessResponse(BaseModel):
    status: Literal["ready", "not_ready"]
    service: str
    dependencies: dict[str, DependencyCheck]
    timestamp: str


async def _check_storage() -> DependencyCheck:
    settings = get_settings()
    if not settings.s3_enabled:
        return DependencyCheck(
            status="disabled",
            required=False,
            detail="Object storage is disabled (S3_ENABLED=false).",
        )
    if not settings.s3_configured:
        return DependencyCheck(
            status="unconfigured",
            required=True,
            detail="S3_ENABLED=true but endpoint or credentials are incomplete.",
        )
    assert settings.s3_endpoint is not None
    assert settings.s3_access_key is not None
    assert settings.s3_secret_key is not None
    try:
        client = S3StorageClient(
            StorageConfig(
                endpoint=settings.s3_endpoint,
                access_key=settings.s3_access_key.get_secret_value(),
                secret_key=settings.s3_secret_key.get_secret_value(),
                bucket=settings.s3_bucket,
                region=settings.s3_region,
                secure=settings.s3_secure,
            )
        )
        ok, detail = await asyncio.to_thread(client.verify_connection)
        return DependencyCheck(
            status="ok" if ok else "unavailable",
            required=True,
            detail=detail,
        )
    except StorageNotConfiguredError as exc:
        return DependencyCheck(status="unconfigured", required=True, detail=str(exc))


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    """Process liveness probe only (does not imply external infra is healthy)."""
    settings = get_settings()
    return HealthResponse(
        status="ok",
        service=settings.app_name,
        version=settings.app_version,
        environment=settings.app_env,
        timestamp=datetime.now(tz=UTC).isoformat(),
    )


@router.get("/ready", response_model=ReadinessResponse)
async def readiness(response: Response) -> ReadinessResponse:
    """Readiness probe checking real connectivity for enabled/required dependencies."""
    settings = get_settings()

    # PostgreSQL is always required for platform persistence.
    if not settings.database_configured:
        postgres_check = DependencyCheck(
            status="unconfigured",
            required=True,
            detail="DATABASE_URL is not configured.",
        )
    else:
        db_ok, db_detail = await db_manager.verify_connection()
        postgres_check = DependencyCheck(
            status="ok" if db_ok else "unavailable",
            required=True,
            detail=db_detail,
        )

    # Redis is optional when REDIS_ENABLED=false; required when enabled.
    if not settings.redis_enabled:
        redis_check = DependencyCheck(
            status="disabled",
            required=False,
            detail="Redis is disabled (REDIS_ENABLED=false).",
        )
    elif not settings.redis_configured:
        redis_check = DependencyCheck(
            status="unconfigured",
            required=True,
            detail="REDIS_ENABLED=true but REDIS_URL is not configured.",
        )
    else:
        redis_ok, redis_detail = await redis_manager.verify_connection()
        redis_check = DependencyCheck(
            status="ok" if redis_ok else "unavailable",
            required=True,
            detail=redis_detail,
        )

    storage_check = await _check_storage()

    dependencies: dict[str, DependencyCheck] = {
        "postgresql": postgres_check,
        "redis": redis_check,
        "object_storage": storage_check,
    }

    all_required_ok = all(dep.status == "ok" for dep in dependencies.values() if dep.required)
    if not all_required_ok:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE

    return ReadinessResponse(
        status="ready" if all_required_ok else "not_ready",
        service=settings.app_name,
        dependencies=dependencies,
        timestamp=datetime.now(tz=UTC).isoformat(),
    )
