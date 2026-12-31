"""SQLAlchemy 2.x models for Investigations and append-only audit events.

Design invariants:
- Financial amounts use Numeric(20, 4), never floating-point.
- Public reference IDs are generated server-side (unique, indexed).
- Victim PII is minimized (reference code and incident summary only).
- Audit events are append-only at the application layer.
"""

from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from apps.api.app.db.base import Base
from apps.api.app.modules.investigations.lifecycle import (
    InvestigationPriority,
    InvestigationSeverity,
    InvestigationStatus,
)
from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship


def utcnow() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(tz=UTC)


class Investigation(Base):
    """Persisted financial-crime investigation record."""

    __tablename__ = "investigations"
    __table_args__ = (
        Index("ix_investigations_status_created", "status", "created_at"),
        Index("ix_investigations_assigned_status", "assigned_to_id", "status"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    reference_id: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String(200), nullable=False, index=True)
    description: Mapped[str] = mapped_column(Text, nullable=False)

    # Classification
    category: Mapped[str] = mapped_column(String(80), nullable=False, index=True)
    fraud_typology: Mapped[str | None] = mapped_column(String(120), nullable=True)
    severity: Mapped[str] = mapped_column(
        String(20), nullable=False, default=InvestigationSeverity.MEDIUM.value, index=True
    )
    priority: Mapped[str] = mapped_column(
        String(10), nullable=False, default=InvestigationPriority.P3.value, index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=InvestigationStatus.DRAFT.value, index=True
    )

    # Ownership
    created_by_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    assigned_to_id: Mapped[str | None] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )

    # Lifecycle timestamps
    opened_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    closure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    # Victim-reported incident context (non-PII reference only)
    victim_reference: Mapped[str | None] = mapped_column(String(80), nullable=True)
    incident_date: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    incident_description: Mapped[str | None] = mapped_column(Text, nullable=True)
    reported_loss_amount: Mapped[Decimal | None] = mapped_column(Numeric(20, 4), nullable=True)
    reported_loss_currency: Mapped[str | None] = mapped_column(String(10), nullable=True)
    reporting_channel: Mapped[str | None] = mapped_column(String(80), nullable=True)

    # Optimistic concurrency counter & audit timestamps
    version: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, index=True
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    audit_events: Mapped[list["InvestigationAuditEvent"]] = relationship(
        back_populates="investigation",
        cascade="all, delete-orphan",
        order_by="InvestigationAuditEvent.created_at.desc()",
    )


class InvestigationAuditEvent(Base):
    """Append-only, SHA-256 hash-chained audit record for investigation changes.

    Legacy rows created prior to migration 0004 retain NULL chain columns so
    they are explicitly distinguishable from cryptographically chained events.
    """

    __tablename__ = "investigation_audit_events"
    __table_args__ = (
        Index(
            "uq_investigation_audit_events_inv_seq",
            "investigation_id",
            "chain_seq",
            unique=True,
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid4()))
    investigation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("investigations.id", ondelete="CASCADE"),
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

    investigation: Mapped[Investigation] = relationship(back_populates="audit_events")
