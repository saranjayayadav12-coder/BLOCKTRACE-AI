"""Real integration tests against live PostgreSQL, Redis, and RustFS 1.1.0.

Run explicitly when Docker Compose services are running:
    uv run pytest tests/integration/test_live_infrastructure.py -v
"""

import asyncio
import hashlib
import os
import sys
from uuid import uuid4

import httpx
import pytest
from apps.api.app.core.config import get_settings
from apps.api.app.core.rate_limit import LoginRateLimiter
from apps.api.app.core.redis import redis_manager
from apps.api.app.main import create_app
from services.evidence.storage import S3StorageClient, StorageConfig, StorageError

if sys.platform == "win32":
    # psycopg3 async requires SelectorEventLoop on Windows.
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_INTEGRATION") != "1",
    reason="Set RUN_LIVE_INTEGRATION=1 with live Postgres/Redis/RustFS containers running.",
)


@pytest.mark.asyncio
async def test_live_rustfs_s3_lifecycle_privacy_and_sha256() -> None:
    settings = get_settings()
    assert settings.s3_enabled and settings.s3_configured
    assert settings.s3_endpoint is not None
    assert settings.s3_access_key is not None
    assert settings.s3_secret_key is not None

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

    # 1. Reachable + bucket created/verified
    client.ensure_bucket()
    ok, _ = client.verify_connection()
    assert ok is True

    # 2. Upload isolated synthetic object
    payload = b"BLOCKTRACE-AI-LIVE-RUSTFS-INTEGRATION-CHECK-" + uuid4().hex.encode("ascii")
    expected_sha256 = hashlib.sha256(payload).hexdigest()
    key = f"integration-tests/{uuid4()}.txt"

    try:
        client.upload_bytes(key, payload, content_type="text/plain")
        assert client.object_exists(key) is True

        # 3. Anonymous unauthenticated HTTP GET must be denied (bucket stays private)
        async with httpx.AsyncClient(timeout=5.0) as http:
            anon = await http.get(f"{settings.s3_endpoint.rstrip('/')}/{settings.s3_bucket}/{key}")
            assert anon.status_code in {401, 403}

        # 4. Metadata retrieval
        meta = client.get_metadata(key)
        assert meta.size_bytes == len(payload)
        assert meta.key == key

        # 5. Download byte-for-byte + exact SHA-256 verification
        downloaded = client.download_bytes(key)
        assert downloaded == payload
        assert hashlib.sha256(downloaded).hexdigest() == expected_sha256
    finally:
        # 6. Delete isolated test object and confirm it is gone
        client.delete_object(key)

    assert client.object_exists(key) is False

    # 7. Invalid credentials rejected
    bad_client = S3StorageClient(
        StorageConfig(
            endpoint=settings.s3_endpoint,
            access_key="invalid-access-key",
            secret_key="invalid-secret-key",
            bucket=settings.s3_bucket,
            region=settings.s3_region,
            secure=settings.s3_secure,
        )
    )
    with pytest.raises(StorageError):
        bad_client.bucket_exists()


@pytest.mark.asyncio
async def test_live_redis_ping_and_distributed_rate_limit() -> None:
    settings = get_settings()
    assert settings.redis_enabled and settings.redis_configured

    redis_manager.initialize(settings)
    try:
        ok, detail = await redis_manager.verify_connection()
        assert ok is True, detail

        limiter = LoginRateLimiter()
        key = f"integration:{uuid4().hex}"
        try:
            assert await limiter.is_limited_async(key, max_attempts=2, window_seconds=30) is False
            await limiter.record_failure_async(key, window_seconds=30)
            assert await limiter.is_limited_async(key, max_attempts=2, window_seconds=30) is False
            await limiter.record_failure_async(key, window_seconds=30)
            assert await limiter.is_limited_async(key, max_attempts=2, window_seconds=30) is True
        finally:
            await limiter.clear_async(key)
        assert await limiter.is_limited_async(key, max_attempts=2, window_seconds=30) is False
    finally:
        await redis_manager.close()


@pytest.mark.asyncio
async def test_live_postgres_and_backend_ready_endpoint() -> None:
    settings = get_settings()
    assert settings.database_configured

    # Ensure RustFS bucket exists before checking /ready
    assert settings.s3_endpoint is not None
    assert settings.s3_access_key is not None
    assert settings.s3_secret_key is not None
    storage = S3StorageClient(
        StorageConfig(
            endpoint=settings.s3_endpoint,
            access_key=settings.s3_access_key.get_secret_value(),
            secret_key=settings.s3_secret_key.get_secret_value(),
            bucket=settings.s3_bucket,
            region=settings.s3_region,
            secure=settings.s3_secure,
        )
    )
    storage.ensure_bucket()

    app = create_app()
    async with (
        app.router.lifespan_context(app),
        httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app),
            base_url="http://testserver",
        ) as client,
    ):
        health = await client.get("/health")
        assert health.status_code == 200
        assert health.json()["status"] == "ok"

        ready = await client.get("/ready")
        assert ready.status_code == 200, ready.json()
        body = ready.json()
        assert body["status"] == "ready"
        assert body["dependencies"]["postgresql"]["status"] == "ok"
        assert body["dependencies"]["redis"]["status"] == "ok"
        assert body["dependencies"]["object_storage"]["status"] == "ok"
