"""Authentication and investigator provisioning API routes."""

import logging

from apps.api.app.core.config import get_settings
from apps.api.app.core.rate_limit import RateLimitUnavailableError, login_rate_limiter
from apps.api.app.db.session import get_db_session
from apps.api.app.modules.auth.dependencies import (
    AuthContext,
    get_auth_context,
    require_csrf,
    require_permission,
    verify_origin_header,
)
from apps.api.app.modules.auth.permissions import Permission, permissions_for_role
from apps.api.app.modules.auth.schemas import (
    AuthSessionResponse,
    CreateUserRequest,
    LoginRequest,
    MessageResponse,
    UserPublic,
)
from apps.api.app.modules.auth.security import normalize_email
from apps.api.app.modules.auth.service import (
    AccountProvisioningError,
    AuthenticationError,
    DuplicateAccountError,
    authenticate_user,
    create_session,
    create_user,
    revoke_session_by_token,
)
from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
_require_users_manage = require_permission(Permission.USERS_MANAGE, csrf_protected=True)


def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


@router.post("/login", response_model=AuthSessionResponse)
async def login(
    payload: LoginRequest,
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> AuthSessionResponse:
    """Authenticate an investigator and establish an opaque server-side session."""
    verify_origin_header(request)
    settings = get_settings()
    ip_addr = _client_ip(request)
    rate_key = f"{ip_addr}:{normalize_email(payload.email)}"

    try:
        limited = await login_rate_limiter.is_limited_async(
            rate_key,
            max_attempts=settings.login_rate_limit_attempts,
            window_seconds=settings.login_rate_limit_window_seconds,
        )
    except RateLimitUnavailableError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    if limited:
        logger.warning("auth_login=rate_limited ip=%s", ip_addr)
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many authentication attempts. Please try again later.",
        )

    try:
        user = await authenticate_user(db, payload.email, payload.password)
    except AuthenticationError as exc:
        await login_rate_limiter.record_failure_async(
            rate_key, settings.login_rate_limit_window_seconds
        )
        logger.info("auth_login=failed ip=%s", ip_addr)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=str(exc),
        ) from exc

    await login_rate_limiter.clear_async(rate_key)
    previous_token = request.cookies.get(settings.session_cookie_name)
    _, raw_session_token, raw_csrf_token = await create_session(
        db,
        user,
        ttl_minutes=settings.session_ttl_minutes,
        user_agent=request.headers.get("user-agent"),
        ip_address=ip_addr,
        previous_raw_token=previous_token,
    )
    # Commit session durably before sending Set-Cookie so immediate follow-up
    # requests never race the yield-dependency commit on PostgreSQL.
    await db.commit()

    max_age = settings.session_ttl_minutes * 60
    response.set_cookie(
        key=settings.session_cookie_name,
        value=raw_session_token,
        max_age=max_age,
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
    )
    response.set_cookie(
        key=settings.csrf_cookie_name,
        value=raw_csrf_token,
        max_age=max_age,
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
        path="/",
    )
    logger.info("auth_login=ok user_id=%s role=%s", user.id, user.role)
    return AuthSessionResponse(
        user=UserPublic.model_validate(user),
        permissions=permissions_for_role(user.role),
        csrf_token=raw_csrf_token,
    )


@router.post("/logout", response_model=MessageResponse)
async def logout(
    request: Request,
    response: Response,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    _auth: AuthContext = Depends(require_csrf),  # noqa: B008
) -> MessageResponse:
    """Revoke the active server-side session and clear auth cookies."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if raw_token:
        await revoke_session_by_token(db, raw_token)
        await db.commit()
    response.delete_cookie(
        key=settings.session_cookie_name,
        path="/",
        httponly=True,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
    )
    response.delete_cookie(
        key=settings.csrf_cookie_name,
        path="/",
        httponly=False,
        secure=settings.session_cookie_secure,
        samesite=settings.session_cookie_samesite,
    )
    logger.info("auth_logout=ok user_id=%s", _auth.user.id)
    return MessageResponse(message="Signed out successfully.")


@router.get("/me", response_model=AuthSessionResponse)
async def me(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
) -> AuthSessionResponse:
    """Return the authenticated investigator identity and platform permissions."""
    settings = get_settings()
    csrf_cookie = request.cookies.get(settings.csrf_cookie_name)
    return AuthSessionResponse(
        user=UserPublic.model_validate(auth.user),
        permissions=permissions_for_role(auth.user.role),
        csrf_token=csrf_cookie,
    )


@router.post("/users", response_model=UserPublic, status_code=status.HTTP_201_CREATED)
async def provision_user(
    payload: CreateUserRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_users_manage),  # noqa: B008
) -> UserPublic:
    """Admin-only endpoint for controlled investigator account provisioning."""
    try:
        user = await create_user(
            db,
            email=payload.email,
            display_name=payload.display_name,
            password=payload.password,
            role=payload.role,
        )
    except DuplicateAccountError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except AccountProvisioningError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    await db.commit()
    logger.info(
        "auth_user_created=ok actor_id=%s target_id=%s role=%s",
        auth.user.id,
        user.id,
        user.role,
    )
    return UserPublic.model_validate(user)
