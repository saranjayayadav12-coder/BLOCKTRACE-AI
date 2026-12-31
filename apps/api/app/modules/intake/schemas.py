"""Pydantic v2 request and response schemas for Victim Intelligence Intake."""

from datetime import datetime
from decimal import Decimal
from typing import Any

from apps.api.app.core.provenance import ChainNetwork, ProvenanceStatus
from apps.api.app.modules.intake.lifecycle import (
    IdentifierVerificationStatus,
    IndicatorType,
    IntakeStatus,
    LossConfidence,
    WalletRole,
)
from pydantic import BaseModel, ConfigDict, Field, field_validator


class CreateIntakeRequest(BaseModel):
    """Create a victim intelligence intake draft linked to an investigation."""

    model_config = ConfigDict(extra="forbid")

    investigation_id: str = Field(min_length=1, max_length=36)
    incident_description: str = Field(min_length=5, max_length=10000)

    reporter_name: str | None = Field(default=None, max_length=120)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=40)
    preferred_contact_method: str | None = Field(default=None, max_length=40)
    country: str | None = Field(default=None, max_length=80)
    jurisdiction: str | None = Field(default=None, max_length=120)
    incident_date: datetime | None = None
    communication_channel: str | None = Field(default=None, max_length=80)
    fraud_category: str | None = Field(default=None, max_length=120)
    reported_loss_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=4
    )
    reported_loss_currency: str | None = Field(default=None, min_length=2, max_length=10)
    loss_confidence: LossConfidence = LossConfidence.UNKNOWN
    investigative_notes: str | None = Field(default=None, max_length=10000)

    @field_validator("reported_loss_currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None


class UpdateIntakeDraftRequest(BaseModel):
    """Update editable fields on a DRAFT intake submission."""

    model_config = ConfigDict(extra="forbid")

    version: int | None = Field(default=None, ge=1)
    reporter_name: str | None = Field(default=None, max_length=120)
    contact_email: str | None = Field(default=None, max_length=320)
    contact_phone: str | None = Field(default=None, max_length=40)
    preferred_contact_method: str | None = Field(default=None, max_length=40)
    country: str | None = Field(default=None, max_length=80)
    jurisdiction: str | None = Field(default=None, max_length=120)
    incident_description: str | None = Field(default=None, min_length=5, max_length=10000)
    incident_date: datetime | None = None
    communication_channel: str | None = Field(default=None, max_length=80)
    fraud_category: str | None = Field(default=None, max_length=120)
    reported_loss_amount: Decimal | None = Field(
        default=None, ge=0, max_digits=20, decimal_places=4
    )
    reported_loss_currency: str | None = Field(default=None, min_length=2, max_length=10)
    loss_confidence: LossConfidence | None = None
    investigative_notes: str | None = Field(default=None, max_length=10000)

    @field_validator("reported_loss_currency")
    @classmethod
    def normalize_currency(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip().upper()
        return cleaned or None


class IntakeActionVersionRequest(BaseModel):
    """Optional optimistic-lock version payload for lifecycle actions."""

    model_config = ConfigDict(extra="forbid")

    version: int | None = Field(default=None, ge=1)


class RejectIntakeRequest(BaseModel):
    """Reject an intake submission with an explicit non-blank reason."""

    model_config = ConfigDict(extra="forbid")

    rejection_reason: str = Field(min_length=5, max_length=2000)
    version: int | None = Field(default=None, ge=1)

    @field_validator("rejection_reason")
    @classmethod
    def validate_reason(cls, value: str) -> str:
        cleaned = value.strip()
        if len(cleaned) < 5:
            raise ValueError("Rejection reason must contain at least 5 non-whitespace characters.")
        return cleaned


class AddWalletRequest(BaseModel):
    """Add a victim-reported wallet address (preserves verbatim input)."""

    model_config = ConfigDict(extra="forbid")

    network: ChainNetwork
    reported_address: str = Field(min_length=3, max_length=160)
    wallet_role: WalletRole = WalletRole.SUSPECT
    reported_exchange_name: str | None = Field(default=None, max_length=120)
    label_notes: str | None = Field(default=None, max_length=500)


class AddTransactionRequest(BaseModel):
    """Add a victim-reported transaction hash (preserves verbatim input)."""

    model_config = ConfigDict(extra="forbid")

    network: ChainNetwork
    reported_tx_hash: str = Field(min_length=8, max_length=128)
    token_identifier: str | None = Field(default=None, max_length=160)
    reported_asset_symbol: str | None = Field(default=None, max_length=32)
    reported_amount: Decimal | None = Field(default=None, ge=0, max_digits=28, decimal_places=8)
    reported_currency: str | None = Field(default=None, max_length=16)
    tx_timestamp: datetime | None = None


class AddIndicatorRequest(BaseModel):
    """Add a victim-reported indicator of compromise."""

    model_config = ConfigDict(extra="forbid")

    indicator_type: IndicatorType
    reported_value: str = Field(min_length=2, max_length=500)
    notes: str | None = Field(default=None, max_length=500)


class WalletResponse(BaseModel):
    id: str
    intake_id: str
    network: ChainNetwork
    reported_address: str
    normalized_address: str | None
    wallet_role: WalletRole
    reported_exchange_name: str | None
    label_notes: str | None
    verification_status: IdentifierVerificationStatus
    created_at: datetime


class TransactionResponse(BaseModel):
    id: str
    intake_id: str
    network: ChainNetwork
    reported_tx_hash: str
    normalized_tx_hash: str | None
    token_identifier: str | None
    reported_asset_symbol: str | None
    reported_amount: str | None
    reported_currency: str | None
    tx_timestamp: datetime | None
    verification_status: IdentifierVerificationStatus
    created_at: datetime


class IndicatorResponse(BaseModel):
    id: str
    intake_id: str
    indicator_type: IndicatorType
    reported_value: str
    notes: str | None
    verification_status: IdentifierVerificationStatus
    created_at: datetime


class EvidenceAttachmentResponse(BaseModel):
    id: str
    intake_id: str
    original_filename: str
    content_type: str
    size_bytes: int
    sha256_digest: str
    uploaded_by_id: str
    uploaded_at: datetime


class IntakeProcessingEventResponse(BaseModel):
    """Append-only intake audit entry with verified internal chain status."""

    id: str
    intake_id: str
    actor_id: str | None
    event_type: str
    metadata_json: dict[str, Any]
    created_at: datetime
    chain_seq: int | None = None
    event_hash: str | None = None
    chain_status: str = "LEGACY_UNCHAINED"


class IntakeListItem(BaseModel):
    """Compact list item — intentionally excludes victim contact PII."""

    id: str
    reference_id: str
    investigation_id: str
    status: IntakeStatus
    provenance_status: ProvenanceStatus
    country: str | None
    jurisdiction: str | None
    fraud_category: str | None
    reported_loss_amount: str | None
    reported_loss_currency: str | None
    loss_confidence: LossConfidence
    wallet_count: int
    transaction_count: int
    evidence_count: int
    version: int
    submitted_at: datetime | None
    created_at: datetime
    updated_at: datetime


class IntakeListResponse(BaseModel):
    items: list[IntakeListItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class IntakeDetailResponse(BaseModel):
    """Full detail response (contact PII redacted for read-only roles)."""

    id: str
    reference_id: str
    investigation_id: str
    created_by_id: str
    status: IntakeStatus
    provenance_status: ProvenanceStatus
    rejection_reason: str | None
    reporter_name: str | None
    contact_email: str | None
    contact_phone: str | None
    preferred_contact_method: str | None
    country: str | None
    jurisdiction: str | None
    incident_description: str
    incident_date: datetime | None
    communication_channel: str | None
    fraud_category: str | None
    reported_loss_amount: str | None
    reported_loss_currency: str | None
    loss_confidence: LossConfidence
    investigative_notes: str | None
    version: int
    submitted_at: datetime | None
    processed_at: datetime | None
    created_at: datetime
    updated_at: datetime
    wallets: list[WalletResponse]
    transactions: list[TransactionResponse]
    indicators: list[IndicatorResponse]
    evidence_attachments: list[EvidenceAttachmentResponse]
