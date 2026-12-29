"""Domain service layer for authentication, sessions, and controlled provisioning."""

from datetime import UTC, datetime, timedelta

from apps.api.app.modules.auth.models import AccountStatus, User, UserRole, UserSession
from apps.api.app.modules.auth.security import (
    generate_opaque_token,
    hash_password,
    hash_token,
    normalize_email,
    verify_dummy_password,
    verify_password,
)
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession


class AuthenticationError(Exception):
    """Generic authentication failure (never leaks email existence)."""


class AccountProvisioningError(Exception):
    """Raised when user creation or bootstrap preconditions fail."""


class DuplicateAccountError(AccountProvisioningError):
    """Raised when an investigator email already exists."""


def _ensure_utc(dt: datetime) -> datetime:
    """Normalize naive datetimes (e.g., from SQLite test DB) to UTC."""
    if dt.tzinfo is None:
        return dt.replace(tzinfo=UTC)
    return dt.astimezone(UTC)


async def authenticate_user(session: AsyncSession, email: str, password: str) -> User:
    """Verify email/password credentials and enforce ACTIVE account status."""
    normalized = normalize_email(email)
    result = await session.execute(select(User).where(User.email == normalized))
    user = result.scalar_one_or_none()

    if user is None:
        verify_dummy_password(password)
        raise AuthenticationError("Invalid email or password.")

    if not verify_password(password, user.password_hash):
        raise AuthenticationError("Invalid email or password.")

    # Do not reveal whether an account is DISABLED or LOCKED on login.
    if user.status != AccountStatus.ACTIVE.value:
        raise AuthenticationError("Invalid email or password.")

    user.last_login_at = datetime.now(tz=UTC)
    await session.flush()
    return user


async def create_session(
    session: AsyncSession,
    user: User,
    ttl_minutes: int,
    *,
    user_agent: str | None = None,
    ip_address: str | None = None,
    previous_raw_token: str | None = None,
) -> tuple[UserSession, str, str]:
    """Create a brand-new server-side session and revoke any prior token (fixation guard)."""
    now = datetime.now(tz=UTC)
    if previous_raw_token:
        await revoke_session_by_token(session, previous_raw_token)

    raw_session_token = generate_opaque_token()
    raw_csrf_token = generate_opaque_token()

    db_session = UserSession(
        user_id=user.id,
        token_hash=hash_token(raw_session_token),
        csrf_token_hash=hash_token(raw_csrf_token),
        created_at=now,
        expires_at=now + timedelta(minutes=ttl_minutes),
        revoked_at=None,
        user_agent=user_agent[:255] if user_agent else None,
        ip_address=ip_address[:64] if ip_address else None,
    )
    session.add(db_session)
    await session.flush()
    return db_session, raw_session_token, raw_csrf_token


async def resolve_session(
    session: AsyncSession,
    raw_token: str,
) -> tuple[UserSession, User] | None:
    """Resolve an opaque session token to an active, unexpired session and ACTIVE user."""
    if not raw_token:
        return None
    token_digest = hash_token(raw_token)
    result = await session.execute(
        select(UserSession, User)
        .join(User, UserSession.user_id == User.id)
        .where(UserSession.token_hash == token_digest)
    )
    row = result.first()
    if row is None:
        return None

    user_session, user = row
    now = datetime.now(tz=UTC)
    if user_session.revoked_at is not None:
        return None
    if _ensure_utc(user_session.expires_at) <= now:
        return None
    if user.status != AccountStatus.ACTIVE.value:
        return None

    return user_session, user


async def revoke_session_by_token(session: AsyncSession, raw_token: str) -> bool:
    """Revoke a session matching the provided raw opaque token."""
    if not raw_token:
        return False
    token_digest = hash_token(raw_token)
    result = await session.execute(
        select(UserSession).where(UserSession.token_hash == token_digest)
    )
    user_session = result.scalar_one_or_none()
    if user_session is None or user_session.revoked_at is not None:
        return False
    user_session.revoked_at = datetime.now(tz=UTC)
    await session.flush()
    return True


async def revoke_all_user_sessions(session: AsyncSession, user_id: str) -> int:
    """Revoke all active sessions for a user (use on password/status/role change)."""
    now = datetime.now(tz=UTC)
    result = await session.execute(
        update(UserSession)
        .where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    await session.flush()
    return int(result.rowcount or 0)  # type: ignore[attr-defined]


async def create_user(
    session: AsyncSession,
    *,
    email: str,
    display_name: str,
    password: str,
    role: UserRole,
) -> User:
    """Create a new investigator account with normalized email and Argon2id password."""
    normalized = normalize_email(email)
    if "@" not in normalized or "." not in normalized.split("@")[-1]:
        raise AccountProvisioningError("A valid email address is required.")
    if len(password) < 12:
        raise AccountProvisioningError("Password must be at least 12 characters.")

    user = User(
        email=normalized,
        display_name=display_name.strip(),
        password_hash=hash_password(password),
        role=role.value,
        status=AccountStatus.ACTIVE.value,
    )
    session.add(user)
    try:
        await session.flush()
    except IntegrityError as exc:
        await session.rollback()
        raise DuplicateAccountError("An account with this email already exists.") from exc
    return user


async def bootstrap_admin(
    session: AsyncSession,
    *,
    email: str,
    display_name: str,
    password: str,
) -> User:
    """Create the initial ADMIN account strictly when zero ADMIN accounts exist."""
    existing = await session.execute(
        select(User.id).where(User.role == UserRole.ADMIN.value).limit(1)
    )
    if existing.scalar_one_or_none() is not None:
        raise AccountProvisioningError("Bootstrap refused: an ADMIN account already exists.")
    return await create_user(
        session,
        email=email,
        display_name=display_name,
        password=password,
        role=UserRole.ADMIN,
    )
