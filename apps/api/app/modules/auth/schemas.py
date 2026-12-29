"""Pydantic v2 request and response schemas for authentication APIs.

Invariant: password hashes and raw session tokens are NEVER exposed in responses.
"""

from datetime import datetime

from apps.api.app.modules.auth.models import AccountStatus, UserRole
from pydantic import BaseModel, ConfigDict, Field


class LoginRequest(BaseModel):
    """Email/password sign-in payload."""

    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=256)


class CreateUserRequest(BaseModel):
    """Admin-controlled investigator account provisioning payload."""

    email: str = Field(min_length=3, max_length=320)
    display_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=12, max_length=256)
    role: UserRole = UserRole.VIEWER


class UserPublic(BaseModel):
    """Serialized safe investigator identity (no password_hash or tokens)."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    email: str
    display_name: str
    role: UserRole
    status: AccountStatus
    created_at: datetime
    last_login_at: datetime | None


class AuthSessionResponse(BaseModel):
    """Response returned by /auth/login and /auth/me."""

    user: UserPublic
    permissions: list[str]
    csrf_token: str | None = None


class MessageResponse(BaseModel):
    """Simple confirmation response."""

    message: str
