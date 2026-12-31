"""Security and functional tests for authentication, sessions, RBAC, CSRF, and bootstrap.

NOTE: Uses an isolated in-memory SQLite database via aiosqlite for fast local
verification. This verifies ORM logic, constraints, Argon2id, sessions, CSRF,
and RBAC, but does NOT replace live PostgreSQL migration/integration testing.
"""

from collections.abc import AsyncGenerator
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
import pytest_asyncio
from apps.api.app.core.config import Settings
from apps.api.app.core.rate_limit import login_rate_limiter
from apps.api.app.db.base import Base
from apps.api.app.db.session import get_db_session
from apps.api.app.main import create_app
from apps.api.app.modules.auth.models import AccountStatus, User, UserRole, UserSession
from apps.api.app.modules.auth.permissions import Permission, has_permission
from apps.api.app.modules.auth.security import hash_token
from apps.api.app.modules.auth.service import (
    AccountProvisioningError,
    bootstrap_admin,
    create_session,
    create_user,
    resolve_session,
    revoke_all_user_sessions,
)
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def _test_settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        cors_allowed_origins="http://localhost:3000",
        session_cookie_secure=False,
        session_cookie_samesite="lax",
        login_rate_limit_attempts=5,
        login_rate_limit_window_seconds=300,
        **overrides,  # type: ignore[arg-type]
    )


@pytest_asyncio.fixture
async def db_session() -> AsyncGenerator[AsyncSession, None]:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)
    async with factory() as session:
        yield session
    await engine.dispose()


@pytest.fixture(autouse=True)
def reset_rate_limiter() -> None:
    login_rate_limiter.reset_all()


@pytest.mark.asyncio
async def test_bootstrap_admin_refuses_repeat(db_session: AsyncSession) -> None:
    admin = await bootstrap_admin(
        db_session,
        email="Admin@BlockTrace.Example",
        display_name="Lead Admin",
        password="VeryStrongPassword!123",
    )
    await db_session.commit()
    assert admin.email == "admin@blocktrace.example"
    assert admin.role == UserRole.ADMIN.value
    assert admin.password_hash.startswith("$argon2id$")

    with pytest.raises(AccountProvisioningError, match="already exists"):
        await bootstrap_admin(
            db_session,
            email="second@blocktrace.example",
            display_name="Second Admin",
            password="AnotherStrongPassword!123",
        )


def test_rbac_permission_matrix() -> None:
    assert has_permission(UserRole.ADMIN, Permission.USERS_MANAGE) is True
    assert has_permission(UserRole.INVESTIGATOR, Permission.USERS_MANAGE) is False
    assert has_permission(UserRole.INVESTIGATOR, Permission.INVESTIGATIONS_WRITE) is True
    assert has_permission(UserRole.ANALYST, Permission.INTELLIGENCE_ANALYZE) is True
    assert has_permission(UserRole.ANALYST, Permission.EVIDENCE_WRITE) is False
    assert has_permission(UserRole.VIEWER, Permission.INVESTIGATIONS_READ) is True
    assert has_permission(UserRole.VIEWER, Permission.INVESTIGATIONS_WRITE) is False
    assert has_permission(UserRole.VIEWER, Permission.EVIDENCE_WRITE) is False


def test_production_settings_enforce_cookie_and_cors_safety() -> None:
    valid_secret = SecretStr("s" * 48)
    valid_db = SecretStr("postgresql+psycopg://u:p@127.0.0.1:5432/blocktrace")
    with pytest.raises(ValueError, match="SESSION_COOKIE_SECURE"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            app_env="production",
            app_debug=False,
            secret_key=valid_secret,
            database_url=valid_db,
            session_cookie_secure=False,
        )
    with pytest.raises(ValueError, match="CORS"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            app_env="development",
            cors_allowed_origins="*",
        )
    with pytest.raises(ValueError, match="SameSite=None"):
        Settings(
            _env_file=None,  # type: ignore[call-arg]
            app_env="development",
            session_cookie_samesite="none",
            session_cookie_secure=False,
        )


@pytest.mark.asyncio
async def test_full_auth_session_csrf_fixation_and_rbac_flow() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as seed_session:
        await create_user(
            seed_session,
            email="admin@agency.example",
            display_name="Admin User",
            password="AdminStrongPassword!123",
            role=UserRole.ADMIN,
        )
        await create_user(
            seed_session,
            email="viewer@agency.example",
            display_name="Viewer User",
            password="ViewerStrongPassword!123",
            role=UserRole.VIEWER,
        )
        disabled_user = await create_user(
            seed_session,
            email="disabled@agency.example",
            display_name="Disabled User",
            password="DisabledStrongPassword!123",
            role=UserRole.INVESTIGATOR,
        )
        disabled_user.status = AccountStatus.DISABLED.value
        locked_user = await create_user(
            seed_session,
            email="locked@agency.example",
            display_name="Locked User",
            password="LockedStrongPassword!123",
            role=UserRole.ANALYST,
        )
        locked_user.status = AccountStatus.LOCKED.value
        await seed_session.commit()

    async def override_db() -> AsyncGenerator[AsyncSession, None]:
        async with factory() as s:
            try:
                yield s
                if s.in_transaction():
                    await s.commit()
            except Exception:
                if s.in_transaction():
                    await s.rollback()
                raise

    settings = _test_settings()
    app = create_app()
    app.dependency_overrides[get_db_session] = override_db

    with (
        patch("apps.api.app.modules.auth.router.get_settings", return_value=settings),
        patch("apps.api.app.modules.auth.dependencies.get_settings", return_value=settings),
        TestClient(app) as client,
    ):
        # 1. Unauthenticated /me rejected
        assert client.get("/api/v1/auth/me").status_code == 401

        # 2. Invalid Origin rejected on login
        bad_origin = client.post(
            "/api/v1/auth/login",
            headers={"Origin": "https://evil.example"},
            json={"email": "admin@agency.example", "password": "AdminStrongPassword!123"},
        )
        assert bad_origin.status_code == 403

        # 3. Generic 401 for wrong password, unknown, disabled, and locked accounts
        for bad_creds in [
            ("admin@agency.example", "wrong-password"),
            ("nobody@agency.example", "AdminStrongPassword!123"),
            ("disabled@agency.example", "DisabledStrongPassword!123"),
            ("locked@agency.example", "LockedStrongPassword!123"),
        ]:
            res = client.post(
                "/api/v1/auth/login",
                json={"email": bad_creds[0], "password": bad_creds[1]},
            )
            assert res.status_code == 401
            assert res.json()["detail"] == "Invalid email or password."

        # 4. Successful login sets HttpOnly session cookie and hides secrets
        login_res = client.post(
            "/api/v1/auth/login",
            headers={"Origin": "http://localhost:3000"},
            json={"email": "ADMIN@agency.example", "password": "AdminStrongPassword!123"},
        )
        assert login_res.status_code == 200
        body = login_res.json()
        assert "password_hash" not in body["user"]
        assert "password" not in body["user"]
        set_cookie_header = login_res.headers.get("set-cookie", "").lower()
        assert "httponly" in set_cookie_header
        assert "samesite=lax" in set_cookie_header

        raw_token_1 = client.cookies.get("bt_session")
        csrf_1 = client.cookies.get("bt_csrf")
        assert raw_token_1 and csrf_1

        # 5. Session token is stored HASHED (never plaintext) in DB
        async with factory() as check_session:
            db_sessions = (await check_session.execute(select(UserSession))).scalars().all()
            assert len(db_sessions) == 1
            assert db_sessions[0].token_hash != raw_token_1
            assert db_sessions[0].token_hash == hash_token(raw_token_1)

        # 6. /me succeeds with valid cookie
        me_res = client.get("/api/v1/auth/me")
        assert me_res.status_code == 200
        assert me_res.json()["user"]["role"] == "ADMIN"

        # 7. Session fixation protection: re-login revokes prior session & issues new token
        login_res_2 = client.post(
            "/api/v1/auth/login",
            json={"email": "admin@agency.example", "password": "AdminStrongPassword!123"},
        )
        assert login_res_2.status_code == 200
        raw_token_2 = client.cookies.get("bt_session")
        csrf_2 = client.cookies.get("bt_csrf")
        assert raw_token_2 and raw_token_2 != raw_token_1
        async with factory() as check_session:
            old_row = (
                await check_session.execute(
                    select(UserSession).where(UserSession.token_hash == hash_token(raw_token_1))
                )
            ).scalar_one()
            assert old_row.revoked_at is not None

        # 8. CSRF required on state-changing admin endpoint
        no_csrf = client.post(
            "/api/v1/auth/users",
            json={
                "email": "inv@agency.example",
                "display_name": "Investigator One",
                "password": "InvestigatorStrongPass!123",
                "role": "INVESTIGATOR",
            },
        )
        assert no_csrf.status_code == 403

        # 9. Admin creates investigator with valid CSRF token
        created = client.post(
            "/api/v1/auth/users",
            headers={"X-CSRF-Token": csrf_2 or "", "Origin": "http://localhost:3000"},
            json={
                "email": "inv@agency.example",
                "display_name": "Investigator One",
                "password": "InvestigatorStrongPass!123",
                "role": "INVESTIGATOR",
            },
        )
        assert created.status_code == 201
        assert "password_hash" not in created.json()

        # 10. Duplicate email rejected (409)
        dup = client.post(
            "/api/v1/auth/users",
            headers={"X-CSRF-Token": csrf_2 or ""},
            json={
                "email": "INV@agency.example",
                "display_name": "Dup",
                "password": "InvestigatorStrongPass!123",
                "role": "VIEWER",
            },
        )
        assert dup.status_code == 409

        # 11. Logout revokes active session
        logout_res = client.post("/api/v1/auth/logout", headers={"X-CSRF-Token": csrf_2 or ""})
        assert logout_res.status_code == 200
        assert client.get("/api/v1/auth/me").status_code == 401

        # 12. Viewer cannot access admin provisioning endpoint (403)
        viewer_login = client.post(
            "/api/v1/auth/login",
            json={"email": "viewer@agency.example", "password": "ViewerStrongPassword!123"},
        )
        assert viewer_login.status_code == 200
        viewer_csrf = client.cookies.get("bt_csrf") or ""
        forbidden = client.post(
            "/api/v1/auth/users",
            headers={"X-CSRF-Token": viewer_csrf},
            json={
                "email": "x@agency.example",
                "display_name": "Blocked",
                "password": "BlockedStrongPassword!123",
                "role": "VIEWER",
            },
        )
        assert forbidden.status_code == 403

        # 13. Expired session is rejected
        async with factory() as exp_session:
            viewer_token = client.cookies.get("bt_session") or ""
            row = (
                await exp_session.execute(
                    select(UserSession).where(UserSession.token_hash == hash_token(viewer_token))
                )
            ).scalar_one()
            row.expires_at = datetime.now(tz=UTC) - timedelta(minutes=5)
            await exp_session.commit()
        assert client.get("/api/v1/auth/me").status_code == 401

        # 14. Login rate limiting triggers 429
        login_rate_limiter.reset_all()
        await login_rate_limiter.clear_async("testclient:brute@agency.example")
        for _ in range(5):
            r = client.post(
                "/api/v1/auth/login",
                json={"email": "brute@agency.example", "password": "wrong"},
            )
            assert r.status_code == 401
        limited = client.post(
            "/api/v1/auth/login",
            json={"email": "brute@agency.example", "password": "wrong"},
        )
        assert limited.status_code == 429
        await login_rate_limiter.clear_async("testclient:brute@agency.example")

        # Confirm User table never leaks via ORM helper check
        async with factory() as user_check:
            users = (await user_check.execute(select(User))).scalars().all()
            assert len(users) == 5

    await engine.dispose()


@pytest.mark.asyncio
async def test_concurrent_sessions_revoke_all_and_disable_user(
    db_session: AsyncSession,
) -> None:
    user = await create_user(
        db_session,
        email="multi@agency.example",
        display_name="Multi Session User",
        password="MultiStrongPassword!123",
        role=UserRole.INVESTIGATOR,
    )
    await db_session.flush()

    _, token_a, _ = await create_session(db_session, user, ttl_minutes=60)
    _, token_b, _ = await create_session(db_session, user, ttl_minutes=60)
    assert token_a != token_b

    # Both concurrent sessions are valid initially
    assert (await resolve_session(db_session, token_a)) is not None
    assert (await resolve_session(db_session, token_b)) is not None

    # Disabling user immediately invalidates session resolution
    user.status = AccountStatus.DISABLED.value
    await db_session.flush()
    assert (await resolve_session(db_session, token_a)) is None
    assert (await resolve_session(db_session, token_b)) is None

    # Re-enable and explicitly revoke all active sessions (e.g., password change)
    user.status = AccountStatus.ACTIVE.value
    await db_session.flush()
    revoked_count = await revoke_all_user_sessions(db_session, user.id)
    assert revoked_count == 2
    assert (await resolve_session(db_session, token_a)) is None
    assert (await resolve_session(db_session, token_b)) is None


@pytest.mark.asyncio
async def test_redis_backed_rate_limiter_and_fallback() -> None:
    from apps.api.app.core.rate_limit import LoginRateLimiter
    from apps.api.app.core.redis import redis_manager
    from redis.exceptions import ConnectionError as RedisConnectionError

    limiter = LoginRateLimiter()

    # Mocked Redis pipeline returning count=5 (at limit)
    fake_pipe = MagicMock()
    fake_pipe.__aenter__ = AsyncMock(return_value=fake_pipe)
    fake_pipe.__aexit__ = AsyncMock(return_value=False)
    fake_pipe.zremrangebyscore = MagicMock()
    fake_pipe.zcard = MagicMock()
    fake_pipe.zadd = MagicMock()
    fake_pipe.expire = MagicMock()
    fake_pipe.execute = AsyncMock(return_value=[0, 5])

    fake_redis = MagicMock()
    fake_redis.pipeline = MagicMock(return_value=fake_pipe)
    fake_redis.delete = AsyncMock()

    with (
        patch.object(redis_manager, "_enabled", True),
        patch.object(redis_manager, "_client", fake_redis),
    ):
        assert await limiter.is_limited_async("127.0.0.1:a@b.com", 5, 300) is True
        await limiter.record_failure_async("127.0.0.1:a@b.com", 300)
        await limiter.clear_async("127.0.0.1:a@b.com")
        fake_redis.delete.assert_awaited_once()

        # When Redis fails in non-production, falls back safely to in-memory window
        fake_pipe.execute = AsyncMock(side_effect=RedisConnectionError("down"))
        assert await limiter.is_limited_async("127.0.0.1:x@y.com", 2, 300) is False
        await limiter.record_failure_async("127.0.0.1:x@y.com", 300)
        await limiter.record_failure_async("127.0.0.1:x@y.com", 300)
        assert await limiter.is_limited_async("127.0.0.1:x@y.com", 2, 300) is True


@pytest.mark.asyncio
async def test_redis_rate_limiter_fails_closed_in_production() -> None:
    from apps.api.app.core.config import get_settings
    from apps.api.app.core.rate_limit import LoginRateLimiter, RateLimitUnavailableError
    from apps.api.app.core.redis import redis_manager
    from redis.exceptions import ConnectionError as RedisConnectionError

    limiter = LoginRateLimiter()
    fake_pipe = MagicMock()
    fake_pipe.__aenter__ = AsyncMock(return_value=fake_pipe)
    fake_pipe.__aexit__ = AsyncMock(return_value=False)
    fake_pipe.zremrangebyscore = MagicMock()
    fake_pipe.zcard = MagicMock()
    fake_pipe.zadd = MagicMock()
    fake_pipe.expire = MagicMock()
    fake_pipe.execute = AsyncMock(side_effect=RedisConnectionError("down"))

    fake_redis = MagicMock()
    fake_redis.pipeline = MagicMock(return_value=fake_pipe)

    prod_settings = get_settings().model_copy(update={"app_env": "production"})
    with (
        patch("apps.api.app.core.rate_limit.get_settings", return_value=prod_settings),
        patch.object(redis_manager, "_enabled", True),
        patch.object(redis_manager, "_client", fake_redis),
    ):
        with pytest.raises(RateLimitUnavailableError):
            await limiter.is_limited_async("127.0.0.1:p@b.com", 5, 300)
        with pytest.raises(RateLimitUnavailableError):
            await limiter.record_failure_async("127.0.0.1:p@b.com", 300)

    # Also fails closed if REDIS_ENABLED=true but client is uninitialized in production
    with (
        patch("apps.api.app.core.rate_limit.get_settings", return_value=prod_settings),
        patch.object(redis_manager, "_enabled", True),
        patch.object(redis_manager, "_client", None),
    ):
        with pytest.raises(RateLimitUnavailableError):
            await limiter.is_limited_async("127.0.0.1:u@b.com", 5, 300)
        with pytest.raises(RateLimitUnavailableError):
            await limiter.record_failure_async("127.0.0.1:u@b.com", 300)
