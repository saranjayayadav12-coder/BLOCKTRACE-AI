"""SQLAlchemy 2.x models for Victim Intelligence Intake.

Design invariants:
- Preserves original victim-reported strings separately from normalized values.
- Distinguishes victim-reported input from independently verified facts.
- Financial amounts use Numeric columns (never floating point).
- Audit trail (`intake_processing_events`) is append-only at application layer.
"""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from apps.api.app.core.provenance import ProvenanceStatus
from apps.api.app.db.base import Base
from apps.api.app.modules.intake.lifecycle import (
    IdentifierVerificationStatus,
    IntakeStatus,
    LossConfidence,
)
from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(tz=UTC)


class VictimIntakeSubmission(Base):
    """Structured victim-reported fraud submission linked to an investigation."""

    __tablename__ = "victim_intake_submissions"
    __table_args__ = (
        Index("ix_intake_investigation_status", "investigation_id", "status"),
        Index("ix_intake_status_created", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    reference_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    investigation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("investigations.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    created_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )

    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=IntakeStatus.DRAFT.value, index=True
    )
    provenance_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=ProvenanceStatus.UNAVAILABLE.value
    )
    rejection_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Minimized reporter contact details (excluded from list responses & audit metadata)
    reporter_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    contact_email: Mapped[str | None] = mapped_column(String(320), nullable=True)
    contact_phone: Mapped[str | None] = mapped_column(String(40), nullable=True)
    preferred_contact_method: Mapped[str | None] = mapped_column(String(40), nullable=True)
    country: Mapped[str | None] = mapped_column(String(80), nullable=True, index=True)
    jurisdiction: Mapped[str | None] = mapped_column(String(120), nullable=True, index=True)

    # Incident details
    incident_description: Mapped[str] = mapped_column(Text, nullable=False)
    incident_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    communication_channel: Mapped[str | None] = mapped_column(String(80), nullable=True)
    fraud_category: Mapped[str | None] = mapped_column(String(120), nullable=True)
    reported_loss_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 4), nullable=True)
    reported_loss_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    loss_confidence: Mapped[str] = mapped_column(
        String(20), nullable=False, default=LossConfidence.UNKNOWN.value
    )
    investigative_notes: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Lifecycle & concurrency
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    submitted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    wallets: Mapped[list["VictimReportedWallet"]] = relationship(
        back_populates="intake", cascade="all, delete-orphan"
    )
    transactions: Mapped[list["VictimReportedTransaction"]] = relationship(
        back_populates="intake", cascade="all, delete-orphan"
    )
    indicators: Mapped[list["VictimReportedIndicator"]] = relationship(
        back_populates="intake", cascade="all, delete-orphan"
    )
    evidence_attachments: Mapped[list["IntakeEvidenceAttachment"]] = relationship(
        back_populates="intake", cascade="all, delete-orphan"
    )
    processing_events: Mapped[list["IntakeProcessingEvent"]] = relationship(
        back_populates="intake",
        cascade="all, delete-orphan",
        order_by="IntakeProcessingEvent.created_at.desc()",
    )


class VictimReportedWallet(Base):
    """Victim-reported wallet address (preserves original verbatim input)."""

    __tablename__ = "victim_reported_wallets"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    intake_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("victim_intake_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    network: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    reported_address: Mapped[str] = mapped_column(String(160), nullable=False)
    normalized_address: Mapped[str | None] = mapped_column(String(160), nullable=True, index=True)
    wallet_role: Mapped[str] = mapped_column(String(20), nullable=False, default="SUSPECT")
    reported_exchange_name: Mapped[str | None] = mapped_column(String(120), nullable=True)
    label_notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=IdentifierVerificationStatus.UNVERIFIED.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    intake: Mapped[VictimIntakeSubmission] = relationship(back_populates="wallets")


class VictimReportedTransaction(Base):
    """Victim-reported transaction hash & asset metadata (unverified on-chain)."""

    __tablename__ = "victim_reported_transactions"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    intake_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("victim_intake_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    network: Mapped[str] = mapped_column(String(32), nullable=False, index=True)
    reported_tx_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    normalized_tx_hash: Mapped[str | None] = mapped_column(String(128), nullable=True, index=True)
    token_identifier: Mapped[str | None] = mapped_column(String(160), nullable=True)
    reported_asset_symbol: Mapped[str | None] = mapped_column(String(32), nullable=True)
    reported_amount: Mapped[Decimal | None] = mapped_column(Numeric(28, 8), nullable=True)
    reported_currency: Mapped[str | None] = mapped_column(String(16), nullable=True)
    tx_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=IdentifierVerificationStatus.UNVERIFIED.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    intake: Mapped[VictimIntakeSubmission] = relationship(back_populates="transactions")


class VictimReportedIndicator(Base):
    """Victim-reported scam indicator (domain, impersonated entity, handle, etc.)."""

    __tablename__ = "victim_reported_indicators"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    intake_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("victim_intake_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    indicator_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    reported_value: Mapped[str] = mapped_column(String(500), nullable=False)
    notes: Mapped[str | None] = mapped_column(String(500), nullable=True)
    verification_status: Mapped[str] = mapped_column(
        String(24), nullable=False, default=IdentifierVerificationStatus.UNVERIFIED.value
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    intake: Mapped[VictimIntakeSubmission] = relationship(back_populates="indicators")


class IntakeEvidenceAttachment(Base):
    """Metadata for supporting evidence uploaded to private S3-compatible storage."""

    __tablename__ = "intake_evidence_attachments"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    intake_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("victim_intake_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    object_key: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    sha256_digest: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    uploaded_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    uploaded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    intake: Mapped[VictimIntakeSubmission] = relationship(back_populates="evidence_attachments")


class IntakeProcessingEvent(Base):
    """Append-only, SHA-256 hash-chained audit record for victim intake actions.

    Separate from investigation_audit_events chains. Legacy rows created prior to
    migration 0005 retain NULL chain columns so they are explicitly distinguishable.
    """

    __tablename__ = "intake_processing_events"
    __table_args__ = (
        Index(
            "uq_intake_processing_events_intake_seq",
            "intake_id",
            "chain_seq",
            unique=True,
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    intake_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("victim_intake_submissions.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    actor_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    event_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    # Cryptographic hash-chain columns (nullable for backward-compatible legacy rows).
    chain_seq: Mapped[int | None] = mapped_column(Integer, nullable=True)
    prev_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)
    event_hash: Mapped[str | None] = mapped_column(String(64), nullable=True)

    intake: Mapped[VictimIntakeSubmission] = relationship(back_populates="processing_events")
