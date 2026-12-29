"""Victim intake lifecycle state machine and canonical enums."""

from enum import StrEnum


class IntakeStatus(StrEnum):
    """Explicit lifecycle statuses for victim intelligence submissions."""

    DRAFT = "DRAFT"
    SUBMITTED = "SUBMITTED"
    UNDER_REVIEW = "UNDER_REVIEW"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    LINKED_TO_INVESTIGATION = "LINKED_TO_INVESTIGATION"


class LossConfidence(StrEnum):
    """Reporter-stated confidence in the reported financial loss amount."""

    CONFIRMED = "CONFIRMED"
    ESTIMATED = "ESTIMATED"
    UNKNOWN = "UNKNOWN"


class WalletRole(StrEnum):
    """Role of a victim-reported wallet address."""

    SUSPECT = "SUSPECT"
    VICTIM = "VICTIM"
    OTHER = "OTHER"


class IdentifierVerificationStatus(StrEnum):
    """Format vs independent verification status (never equates format with truth)."""

    UNVERIFIED = "UNVERIFIED"
    FORMAT_VALID = "FORMAT_VALID"
    FORMAT_INVALID = "FORMAT_INVALID"
    VERIFIED = "VERIFIED"


class IndicatorType(StrEnum):
    """Categorized victim-reported indicator of compromise."""

    DOMAIN = "DOMAIN"
    URL = "URL"
    EMAIL = "EMAIL"
    PHONE = "PHONE"
    SOCIAL_HANDLE = "SOCIAL_HANDLE"
    IMPERSONATED_ENTITY = "IMPERSONATED_ENTITY"
    SCAM_TECHNIQUE = "SCAM_TECHNIQUE"
    OTHER = "OTHER"


class IntakeEventType(StrEnum):
    """Append-only audit event categories for victim intake."""

    DRAFT_CREATED = "DRAFT_CREATED"
    DRAFT_UPDATED = "DRAFT_UPDATED"
    SUBMITTED = "SUBMITTED"
    REVIEW_STARTED = "REVIEW_STARTED"
    ACCEPTED = "ACCEPTED"
    REJECTED = "REJECTED"
    LINKED = "LINKED"
    WALLET_ADDED = "WALLET_ADDED"
    TRANSACTION_ADDED = "TRANSACTION_ADDED"
    INDICATOR_ADDED = "INDICATOR_ADDED"
    EVIDENCE_UPLOADED = "EVIDENCE_UPLOADED"


ALLOWED_INTAKE_TRANSITIONS: dict[IntakeStatus, frozenset[IntakeStatus]] = {
    IntakeStatus.DRAFT: frozenset({IntakeStatus.SUBMITTED}),
    IntakeStatus.SUBMITTED: frozenset({IntakeStatus.UNDER_REVIEW}),
    IntakeStatus.UNDER_REVIEW: frozenset({IntakeStatus.ACCEPTED, IntakeStatus.REJECTED}),
    IntakeStatus.ACCEPTED: frozenset({IntakeStatus.LINKED_TO_INVESTIGATION}),
    IntakeStatus.REJECTED: frozenset(),
    IntakeStatus.LINKED_TO_INVESTIGATION: frozenset(),
}


def can_transition_intake(current: str | IntakeStatus, target: str | IntakeStatus) -> bool:
    """Return True if transitioning intake status from `current` to `target` is valid."""
    try:
        src = IntakeStatus(current)
        dst = IntakeStatus(target)
    except ValueError:
        return False
    return dst in ALLOWED_INTAKE_TRANSITIONS.get(src, frozenset())
