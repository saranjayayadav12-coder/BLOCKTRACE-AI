"""Mocked unit tests for foundation, configuration, database, Redis, storage, and probes.

IMPORTANT: These are UNIT TESTS using mocks/stubs. They do NOT verify live
PostgreSQL, Redis, MinIO, or blockchain provider connectivity.
"""

import io
from datetime import UTC, datetime
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from apps.api.app.core.config import Settings, get_settings
from apps.api.app.core.provenance import (
    CHAIN_MODELS,
    ChainModel,
    ChainNetwork,
    ProvenanceStatus,
)
from apps.api.app.core.redis import RedisManager
from apps.api.app.db.session import DatabaseManager, DatabaseNotConfiguredError
from apps.api.app.main import create_app
from botocore.exceptions import ClientError
from fastapi.testclient import TestClient
from pydantic import SecretStr
from redis.exceptions import ConnectionError as RedisConnectionError
from services.evidence.storage import (
    S3StorageClient,
    StorageConfig,
    StorageError,
    StorageNotConfiguredError,
)
from sqlalchemy.exc import OperationalError


def _make_settings(**overrides: Any) -> Settings:
    return Settings(_env_file=None, **overrides)  # type: ignore[call-arg]


# ---------------------------------------------------------------------------
# Provenance & Settings
# ---------------------------------------------------------------------------


def test_provenance_and_chain_models() -> None:
    assert ProvenanceStatus.LIVE == "LIVE"
    assert ProvenanceStatus.UNAVAILABLE == "UNAVAILABLE"
    assert CHAIN_MODELS[ChainNetwork.BITCOIN] == ChainModel.BITCOIN_UTXO
    assert CHAIN_MODELS[ChainNetwork.ETHEREUM] == ChainModel.EVM_ACCOUNT


def test_production_settings_reject_weak_secret() -> None:
    with pytest.raises(ValueError, match="SECRET_KEY"):
        _make_settings(
            app_env="production",
            app_debug=False,
            secret_key=SecretStr("short"),
            database_url=SecretStr("postgresql+psycopg://user:pass@localhost:5432/blocktrace"),
        )


def test_production_settings_reject_wildcard_cors_and_insecure_s3() -> None:
    valid_secret = SecretStr("x" * 48)
    with pytest.raises(ValueError, match="CORS"):
        _make_settings(
            app_env="production",
            app_debug=False,
            secret_key=valid_secret,
            database_url=SecretStr("postgresql+psycopg://user:pass@localhost:5432/blocktrace"),
            cors_allowed_origins="*",
        )
    with pytest.raises(ValueError, match="S3_SECURE"):
        _make_settings(
            app_env="production",
            app_debug=False,
            secret_key=valid_secret,
            database_url=SecretStr("postgresql+psycopg://user:pass@localhost:5432/blocktrace"),
            session_cookie_secure=True,
            s3_enabled=True,
            s3_secure=False,
        )


def test_settings_secret_str_does_not_leak_in_repr() -> None:
    sentinel = "super-sensitive-credential-value-12345"
    settings = _make_settings(secret_key=SecretStr(sentinel), database_url=SecretStr(sentinel))
    assert sentinel not in repr(settings)


# ---------------------------------------------------------------------------
# DatabaseManager (mocked unit tests)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_database_manager_unconfigured() -> None:
    manager = DatabaseManager()
    manager.initialize(_make_settings(database_url=None))
    assert not manager.is_initialized
    ok, detail = await manager.verify_connection()
    assert ok is False
    assert "not initialized" in detail.lower()
    with pytest.raises(DatabaseNotConfiguredError):
        async for _ in manager.session():
            pass


@pytest.mark.asyncio
async def test_database_manager_session_commit_and_rollback() -> None:
    manager = DatabaseManager()
    mock_session = AsyncMock()
    mock_session.in_transaction = MagicMock(return_value=True)
    mock_cm = AsyncMock()
    mock_cm.__aenter__.return_value = mock_session
    mock_cm.__aexit__.return_value = False
    manager._session_factory = MagicMock(return_value=mock_cm)

    async for session in manager.session():
        assert session is mock_session
    mock_session.commit.assert_awaited_once()
    mock_session.rollback.assert_not_awaited()

    mock_session.reset_mock()
    mock_session.in_transaction = MagicMock(return_value=True)
    gen = manager.session()
    yielded = await anext(gen)
    assert yielded is mock_session
    with pytest.raises(RuntimeError, match="boom"):
        await gen.athrow(RuntimeError("boom"))
    mock_session.rollback.assert_awaited_once()


@pytest.mark.asyncio
async def test_database_manager_verify_handles_failure_without_secret_leak() -> None:
    manager = DatabaseManager()
    mock_engine = MagicMock()
    mock_conn_cm = AsyncMock()
    mock_conn_cm.__aenter__.side_effect = OperationalError("SELECT 1", {}, Exception("db-secret"))
    mock_engine.connect.return_value = mock_conn_cm
    mock_engine.dispose = AsyncMock()
    manager._engine = mock_engine

    ok, detail = await manager.verify_connection()
    assert ok is False
    assert "OperationalError" in detail
    assert "db-secret" not in detail

    await manager.dispose()
    mock_engine.dispose.assert_awaited_once()
    assert not manager.is_initialized


# ---------------------------------------------------------------------------
# RedisManager (mocked unit tests)
# ---------------------------------------------------------------------------


@pytest.mark.asyncio
async def test_redis_manager_disabled_mode() -> None:
    manager = RedisManager()
    manager.initialize(_make_settings(redis_enabled=False))
    assert not manager.is_enabled
    assert not manager.is_initialized
    ok, detail = await manager.verify_connection()
    assert ok is False
    assert "disabled" in detail.lower()


@pytest.mark.asyncio
async def test_redis_manager_ping_success_failure_and_close() -> None:
    manager = RedisManager()
    fake_client = AsyncMock()
    fake_client.ping.return_value = True

    with patch("apps.api.app.core.redis.aioredis.from_url", return_value=fake_client):
        manager.initialize(
            _make_settings(redis_enabled=True, redis_url=SecretStr("redis://127.0.0.1:6379/0"))
        )
    assert manager.is_initialized
    ok, _ = await manager.verify_connection()
    assert ok is True

    fake_client.ping.side_effect = RedisConnectionError("connection refused")
    ok, detail = await manager.verify_connection()
    assert ok is False
    assert "ConnectionError" in detail

    await manager.close()
    fake_client.aclose.assert_awaited_once()
    assert not manager.is_initialized


# ---------------------------------------------------------------------------
# S3StorageClient (mocked unit tests)
# ---------------------------------------------------------------------------


def _make_storage_config() -> StorageConfig:
    return StorageConfig(
        endpoint="http://127.0.0.1:9000",
        access_key="test-access-key",
        secret_key="test-secret-key",
        bucket="blocktrace-evidence",
        region="us-east-1",
        secure=False,
    )


def test_storage_config_validation() -> None:
    with pytest.raises(StorageNotConfiguredError):
        S3StorageClient(StorageConfig(endpoint="", access_key="a", secret_key="b", bucket="bucket"))


def test_storage_bucket_and_object_operations_mocked() -> None:
    fake_s3 = MagicMock()
    fake_s3.head_bucket.side_effect = ClientError(
        {"Error": {"Code": "404", "Message": "Not Found"}},
        "HeadBucket",
    )
    fake_s3.get_object.return_value = {"Body": io.BytesIO(b"evidence-bytes")}
    fake_s3.head_object.return_value = {
        "ContentLength": 14,
        "ContentType": "text/plain",
        "ETag": '"abc123"',
        "LastModified": datetime(2026, 12, 29, tzinfo=UTC),
    }

    client = S3StorageClient(_make_storage_config(), client=fake_s3)
    assert client.ensure_bucket() is True
    fake_s3.create_bucket.assert_called_once_with(
        Bucket="blocktrace-evidence",
        ACL="private",
    )

    client.upload_bytes("cases/1/report.txt", b"evidence-bytes", "text/plain")
    fake_s3.put_object.assert_called_once()
    assert fake_s3.put_object.call_args.kwargs["ACL"] == "private"

    assert client.download_bytes("cases/1/report.txt") == b"evidence-bytes"
    assert client.object_exists("cases/1/report.txt") is True

    meta = client.get_metadata("cases/1/report.txt")
    assert meta.size_bytes == 14
    assert meta.etag == "abc123"


def test_storage_rejects_path_traversal_keys() -> None:
    fake_s3 = MagicMock()
    client = S3StorageClient(_make_storage_config(), client=fake_s3)
    for bad_key in ["", "/etc/passwd", "../secret.txt", "cases/../other.txt", "a\\b"]:
        with pytest.raises(ValueError, match="safe"):
            client.upload_bytes(bad_key, b"data")
        with pytest.raises(ValueError, match="safe"):
            client.download_bytes(bad_key)


def test_storage_failure_sanitizes_errors() -> None:
    fake_s3 = MagicMock()
    fake_s3.head_bucket.side_effect = ClientError(
        {"Error": {"Code": "AccessDenied", "Message": "bad test-secret-key"}},
        "HeadBucket",
    )
    client = S3StorageClient(_make_storage_config(), client=fake_s3)
    with pytest.raises(StorageError) as exc_info:
        client.bucket_exists()
    assert "test-secret-key" not in str(exc_info.value)


# ---------------------------------------------------------------------------
# /health & /ready endpoints
# ---------------------------------------------------------------------------


def test_health_endpoint_returns_ok_and_security_headers() -> None:
    app = create_app()
    client = TestClient(app)

    response = client.get("/health")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ok"
    assert payload["service"] == "BLOCKTRACE AI"
    assert "X-Request-ID" in response.headers
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["X-Frame-Options"] == "DENY"


def test_ready_endpoint_returns_503_when_postgres_unconfigured() -> None:
    get_settings.cache_clear()
    app = create_app()
    with patch(
        "apps.api.app.api.routes.health.get_settings",
        return_value=_make_settings(database_url=None, redis_enabled=False, s3_enabled=False),
    ):
        client = TestClient(app)
        response = client.get("/ready")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "not_ready"
    assert payload["dependencies"]["postgresql"]["status"] == "unconfigured"
    assert payload["dependencies"]["postgresql"]["required"] is True
    assert payload["dependencies"]["redis"]["status"] == "disabled"
    assert payload["dependencies"]["redis"]["required"] is False
    assert payload["dependencies"]["object_storage"]["status"] == "disabled"
    assert payload["dependencies"]["object_storage"]["required"] is False


def test_ready_endpoint_returns_200_when_required_ok_and_optional_disabled() -> None:
    settings = _make_settings(
        database_url=SecretStr("postgresql+psycopg://u:p@127.0.0.1:5432/blocktrace"),
        redis_enabled=False,
        s3_enabled=False,
    )
    app = create_app()
    with (
        patch("apps.api.app.api.routes.health.get_settings", return_value=settings),
        patch.object(
            DatabaseManager,
            "verify_connection",
            new=AsyncMock(return_value=(True, "PostgreSQL connection verified.")),
        ),
    ):
        client = TestClient(app)
        response = client.get("/ready")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert payload["dependencies"]["postgresql"]["status"] == "ok"


def test_ready_endpoint_returns_503_when_enabled_redis_fails() -> None:
    settings = _make_settings(
        database_url=SecretStr("postgresql+psycopg://u:p@127.0.0.1:5432/blocktrace"),
        redis_enabled=True,
        redis_url=SecretStr("redis://127.0.0.1:6379/0"),
        s3_enabled=False,
    )
    app = create_app()
    with (
        patch("apps.api.app.api.routes.health.get_settings", return_value=settings),
        patch.object(
            DatabaseManager,
            "verify_connection",
            new=AsyncMock(return_value=(True, "PostgreSQL connection verified.")),
        ),
        patch.object(
            RedisManager,
            "verify_connection",
            new=AsyncMock(return_value=(False, "Redis connection failed (ConnectionError).")),
        ),
    ):
        client = TestClient(app)
        response = client.get("/ready")

    assert response.status_code == 503
    payload = response.json()
    assert payload["status"] == "not_ready"
    assert payload["dependencies"]["redis"]["status"] == "unavailable"
    assert payload["dependencies"]["redis"]["required"] is True
