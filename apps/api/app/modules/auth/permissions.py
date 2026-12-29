"""Centralized platform-level RBAC permissions matrix.

Design note:
- Route handlers never compare role strings directly.
- Future investigation-level ownership/assignment policies will layer on top
  of these platform permissions without changing authentication or sessions.
"""

from enum import StrEnum

from apps.api.app.modules.auth.models import UserRole


class Permission(StrEnum):
    """Platform-level capability permissions."""

    USERS_MANAGE = "users:manage"
    ADMIN_ACCESS = "admin:access"
    INVESTIGATIONS_READ = "investigations:read"
    INVESTIGATIONS_READ_ALL = "investigations:read_all"
    INVESTIGATIONS_WRITE = "investigations:write"
    INVESTIGATIONS_ASSIGN = "investigations:assign"
    INVESTIGATIONS_CLOSE = "investigations:close"
    INVESTIGATIONS_REOPEN = "investigations:reopen"
    INTELLIGENCE_READ = "intelligence:read"
    INTELLIGENCE_ANALYZE = "intelligence:analyze"
    EVIDENCE_READ = "evidence:read"
    EVIDENCE_WRITE = "evidence:write"
    REPORTS_READ = "reports:read"
    REPORTS_WRITE = "reports:write"


ROLE_PERMISSIONS: dict[UserRole, frozenset[Permission]] = {
    UserRole.ADMIN: frozenset(Permission),
    UserRole.INVESTIGATOR: frozenset(
        {
            Permission.INVESTIGATIONS_READ,
            Permission.INVESTIGATIONS_WRITE,
            Permission.INVESTIGATIONS_CLOSE,
            Permission.INTELLIGENCE_READ,
            Permission.INTELLIGENCE_ANALYZE,
            Permission.EVIDENCE_READ,
            Permission.EVIDENCE_WRITE,
            Permission.REPORTS_READ,
            Permission.REPORTS_WRITE,
        }
    ),
    UserRole.ANALYST: frozenset(
        {
            Permission.INVESTIGATIONS_READ,
            Permission.INTELLIGENCE_READ,
            Permission.INTELLIGENCE_ANALYZE,
            Permission.EVIDENCE_READ,
            Permission.REPORTS_READ,
        }
    ),
    UserRole.VIEWER: frozenset(
        {
            Permission.INVESTIGATIONS_READ,
            Permission.INTELLIGENCE_READ,
            Permission.EVIDENCE_READ,
            Permission.REPORTS_READ,
        }
    ),
}


def has_permission(role: str | UserRole, permission: Permission) -> bool:
    """Return True if the given role grants the requested platform permission."""
    try:
        resolved = UserRole(role)
    except ValueError:
        return False
    return permission in ROLE_PERMISSIONS.get(resolved, frozenset())


def permissions_for_role(role: str | UserRole) -> list[str]:
    """Return sorted permission strings granted to a role (for /auth/me display)."""
    try:
        resolved = UserRole(role)
    except ValueError:
        return []
    return sorted(p.value for p in ROLE_PERMISSIONS.get(resolved, frozenset()))
