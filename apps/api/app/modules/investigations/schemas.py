"""Pydantic v2 request and response schemas for Investigation Management."""

from datetime import datetime
from decimal import Decimal
from typing import Any, Literal

from apps.api.app.modules.investigations.lifecycle import (
    InvestigationPriority,
    InvestigationSeverity,
    InvestigationStatus,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator


class CreateInvestigationRequest(BaseModel):
    """Create a new financial-crime investigation."""

    model_config = ConfigDict(extra="forbid")

    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=5, max_length=10000)
    category: str = Field(min_length=2, max_length=80)
    fraud_typology: str | None = Field(default=None, max_length=120)
    severity: InvestigationSeverity = InvestigationSeverity.MEDIUM
    priority: InvestigationPriority = InvestigationPriority.P3
    open_immediately: bool = False

    # Optional non-PII victim-reported incident metadata
    victim_reference: str | None = Field(default=None, max_length=80)
    incident_date: datetime | None = None
    incident_description: str | None = Field(default=None, max_length=10000)
    reported_loss_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=4
    )
    reported_loss_currency: str | None = Field(default=None, min_length=2, max_length=10)
    reporting_channel: str | None = Field(default=None, max_length=80)

    @field_validator("reported_loss_currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None


class UpdateInvestigationRequest(BaseModel):
    """Update editable investigation metadata (status changes use dedicated routes)."""

    model_config = ConfigDict(extra="forbid")

    version: int | None = Field(default=None, ge=1)
    title: str | None = Field(default=None, min_length=3, max_length=200)
    description: str | None = Field(default=None, min_length=5, max_length=10000)
    category: str | None = Field(default=None, min_length=2, max_length=80)
    fraud_typology: str | None = Field(default=None, max_length=120)
    severity: InvestigationSeverity | None = None
    priority: InvestigationPriority | None = None
    victim_reference: str | None = Field(default=None, max_length=80)
    incident_date: datetime | None = None
    incident_description: str | None = Field(default=None, max_length=10000)
    reported_loss_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=4
    )
    reported_loss_currency: str | None = Field(default=None, min_length=2, max_length=10)
    reporting_channel: str | None = Field(default=None, max_length=80)

    @field_validator("reported_loss_currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None


class AssignInvestigationRequest(BaseModel):
    """Assign or unassign an eligible investigator."""

    model_config = ConfigDict(extra="forbid")

    assigned_to_id: str | None = Field(default=None, min_length=1, max_length=36)
    version: int | None = Field(default=None, ge=1)


class ChangeStatusRequest(BaseModel):
    """Transition an investigation to a permitted lifecycle status."""

    model_config = ConfigDict(extra="forbid")

    status: InvestigationStatus
    version: int | None = Field(default=None, ge=1)


class CloseInvestigationRequest(BaseModel):
    """Close an investigation with an explicit reason."""

    model_config = ConfigDict(extra="forbid")

    closure_reason: str = Field(min_length=5, max_length=2000)
    version: int | None = Field(default=None, ge=1)

    @field_validator("closure_reason")
    @classmethod
    def validate_non_blank_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Closure reason must contain at least 5 non-whitespace characters.")
        return cleaned


class ReopenInvestigationRequest(BaseModel):
    """Optional optimistic-lock payload for reopening a closed investigation."""

    model_config = ConfigDict(extra="forbid")

    version: int | None = Field(default=None, ge=1)


class UserSummary(BaseModel):
    """Safe minimal user summary for creator/assignee display."""

    model_config = ConfigDict(from_attributes=True)

    id: str
    display_name: str
    email: str
    role: str


class EvidenceSummary(BaseModel):
    """Derived evidence counts. Null values honestly signify modules not yet built."""

    evidence_count: int | None = None
    wallet_count: int | None = None
    transaction_count: int | None = None


class InvestigationResponse(BaseModel):
    """Full persisted investigation detail response."""

    id: str
    reference_id: str
    title: str
    description: str
    category: str
    fraud_typology: str | None
    severity: InvestigationSeverity
    priority: InvestigationPriority
    status: InvestigationStatus
    created_by: UserSummary
    assigned_to: UserSummary | None
    opened_at: datetime | None
    closed_at: datetime | None
    closure_reason: str | None
    victim_reference: str | None
    incident_date: datetime | None
    incident_description: str | None
    reported_loss_amount: str | None
    reported_loss_currency: str | None
    reporting_channel: str | None
    version: int
    created_at: datetime
    updated_at: datetime
    allowed_next_statuses: list[str]
    evidence_summary: EvidenceSummary


class InvestigationListItem(BaseModel):
    """Compact row schema for paginated investigation lists."""

    id: str
    reference_id: str
    title: str
    category: str
    severity: InvestigationSeverity
    priority: InvestigationPriority
    status: InvestigationStatus
    created_by: UserSummary
    assigned_to: UserSummary | None
    reported_loss_amount: str | None
    reported_loss_currency: str | None
    version: int
    created_at: datetime
    updated_at: datetime


class InvestigationListResponse(BaseModel):
    """Paginated investigation listing response."""

    items: list[InvestigationListItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class InvestigationAuditEventResponse(BaseModel):
    """Append-only audit trail entry with verified internal chain status.

    Statuses:
    - CHAINED_VERIFIED: SHA-256 hash, prev_hash link, and sequence verified internally
      (does NOT imply verification against an external signed checkpoint).
    - LEGACY_UNCHAINED: pre-0004 row with NULL chain columns.
    - INVALID: partial chain columns or failed cryptographic chain verification.
    """

    id: str
    investigation_id: str
    actor: UserSummary | None
    event_type: str
    metadata_json: dict[str, Any]
    created_at: datetime
    chain_seq: int | None = None
    event_hash: str | None = None
    chain_status: Literal["CHAINED_VERIFIED", "LEGACY_UNCHAINED", "INVALID"]
