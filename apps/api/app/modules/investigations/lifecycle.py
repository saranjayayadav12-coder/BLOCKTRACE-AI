"""Explicit investigation lifecycle state machine and enums."""

from enum import StrEnum


class InvestigationStatus(StrEnum):
    """Canonical lifecycle statuses for forensic investigations."""

    DRAFT = "DRAFT"
    OPEN = "OPEN"
    UNDER_INVESTIGATION = "UNDER_INVESTIGATION"
    ON_HOLD = "ON_HOLD"
    CLOSED = "CLOSED"


class InvestigationSeverity(StrEnum):
    """Case severity classification."""

    LOW = "LOW"
    MEDIUM = "MEDIUM"
    HIGH = "HIGH"
    CRITICAL = "CRITICAL"


class InvestigationPriority(StrEnum):
    """Operational triage priority."""

    P1 = "P1"
    P2 = "P2"
    P3 = "P3"
    P4 = "P4"


class InvestigationEventType(StrEnum):
    """Append-only audit event categories."""

    CREATED = "CREATED"
    UPDATED = "UPDATED"
    ASSIGNED = "ASSIGNED"
    STATUS_CHANGED = "STATUS_CHANGED"
    CLOSED = "CLOSED"
    REOPENED = "REOPENED"
    WALLET_LINKED = "WALLET_LINKED"


ALLOWED_TRANSITIONS: dict[InvestigationStatus, frozenset[InvestigationStatus]] = {
    InvestigationStatus.DRAFT: frozenset({InvestigationStatus.OPEN}),
    InvestigationStatus.OPEN: frozenset(
        {
            InvestigationStatus.UNDER_INVESTIGATION,
            InvestigationStatus.ON_HOLD,
            InvestigationStatus.CLOSED,
        }
    ),
    InvestigationStatus.UNDER_INVESTIGATION: frozenset(
        {
            InvestigationStatus.ON_HOLD,
            InvestigationStatus.CLOSED,
        }
    ),
    InvestigationStatus.ON_HOLD: frozenset(
        {
            InvestigationStatus.UNDER_INVESTIGATION,
            InvestigationStatus.CLOSED,
        }
    ),
    InvestigationStatus.CLOSED: frozenset(),
}


def can_transition(current: str | InvestigationStatus, target: str | InvestigationStatus) -> bool:
    """Return True if transitioning from `current` to `target` is permitted."""
    try:
        src = InvestigationStatus(current)
        dst = InvestigationStatus(target)
    except ValueError:
        return False
    return dst in ALLOWED_TRANSITIONS.get(src, frozenset())


def allowed_next_statuses(current: str | InvestigationStatus) -> list[str]:
    """Return sorted allowed next statuses for UI guidance."""
    try:
        src = InvestigationStatus(current)
    except ValueError:
        return []
    return sorted(s.value for s in ALLOWED_TRANSITIONS.get(src, frozenset()))
