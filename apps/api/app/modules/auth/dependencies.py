"""FastAPI authentication, CSRF/Origin validation, and RBAC dependencies."""

from collections.abc import Awaitable, Callable
from dataclasses import dataclass

from apps.api.app.core.config import get_settings
from apps.api.app.db.session import get_db_session
from apps.api.app.modules.auth.models import User, UserSession
from apps.api.app.modules.auth.permissions import Permission, has_permission
from apps.api.app.modules.auth.security import constant_time_equals, hash_token
from apps.api.app.modules.auth.service import resolve_session
from fastapi import Depends, HTTPException, Request, status
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class AuthContext:
    """Verified server-side authentication context for the current request."""

    user: User
    session: UserSession


def verify_origin_header(request: Request) -> None:
    """Reject cross-origin requests carrying an Origin not in CORS_ALLOWED_ORIGINS."""
    origin = request.headers.get("origin")
    if origin is None:
        return
    settings = get_settings()
    if origin not in settings.cors_origins_list:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Request origin is not permitted.",
        )


async def get_auth_context(
    request: Request,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> AuthContext:
    """Resolve and validate the opaque session cookie against PostgreSQL."""
    settings = get_settings()
    raw_token = request.cookies.get(settings.session_cookie_name)
    if not raw_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Authentication required.",
        )

    resolved = await resolve_session(db, raw_token)
    if resolved is None:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Session is invalid or expired.",
        )
    user_session, user = resolved
    return AuthContext(user=user, session=user_session)


async def require_csrf(
    request: Request,
    auth: AuthContext = Depends(get_auth_context),  # noqa: B008
) -> AuthContext:
    """Validate Origin + CSRF double-submit header for state-changing requests."""
    verify_origin_header(request)
    settings = get_settings()
    header_token = request.headers.get(settings.csrf_header_name)
    cookie_token = request.cookies.get(settings.csrf_cookie_name)
    if not header_token or not cookie_token:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed.",
        )
    if not constant_time_equals(header_token, cookie_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed.",
        )
    if not constant_time_equals(hash_token(header_token), auth.session.csrf_token_hash):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="CSRF validation failed.",
        )
    return auth


def require_permission(
    permission: Permission,
    *,
    csrf_protected: bool = False,
) -> Callable[..., Awaitable[AuthContext]]:
    """Return a FastAPI dependency enforcing a centralized platform permission."""
    auth_dep = require_csrf if csrf_protected else get_auth_context

    async def _checker(
        auth: AuthContext = Depends(auth_dep),  # noqa: B008
    ) -> AuthContext:
        if not has_permission(auth.user.role, permission):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Insufficient permissions for this action.",
            )
        return auth

    return _checker
