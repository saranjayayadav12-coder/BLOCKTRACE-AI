"""SQLAlchemy 2.x models for Phase 07 Wallet & Transaction Intelligence.

Design rules:
- Arbitrary-precision blockchain quantities (uint256 wei / ERC-20 amounts) are
  stored as exact integer strings (`String(80)`) and normalized decimal strings
  (`String(120)`) — NEVER binary floats.
- Bitcoin UTXO inputs/outputs are preserved in structured JSON columns.
- Zero private keys, seed phrases, or provider secrets are ever persisted.
- Every record retains explicit provenance, provider name, and retrieval timestamp.
"""

import uuid
from datetime import UTC, datetime
from typing import Any

from apps.api.app.db.base import Base
from sqlalchemy import (
    JSON,
    BigInteger,
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column


def _utc_now() -> datetime:
    return datetime.now(tz=UTC)


def _new_uuid() -> str:
    return str(uuid.uuid4())


class WalletProfile(Base):
    """Normalized persisted wallet profile keyed uniquely by (network, address_normalized)."""

    __tablename__ = "wallet_profiles"
    __table_args__ = (
        UniqueConstraint("network", "address_normalized", name="uq_wallet_profiles_net_addr"),
        Index("ix_wallet_profiles_network_addr", "network", "address_normalized"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    network: Mapped[str] = mapped_column(String(32), nullable=False)
    chain_model: Mapped[str] = mapped_column(String(32), nullable=False)
    address_original: Mapped[str] = mapped_column(String(128), nullable=False)
    address_normalized: Mapped[str] = mapped_column(String(128), nullable=False)
    validation_status: Mapped[str] = mapped_column(String(32), nullable=False)
    native_symbol: Mapped[str] = mapped_column(String(16), nullable=False)

    balance_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    balance_decimal: Mapped[str | None] = mapped_column(String(120), nullable=True)
    balance_status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNAVAILABLE")

    tx_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    incoming_tx_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outgoing_tx_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    total_incoming_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    total_incoming_decimal: Mapped[str | None] = mapped_column(String(120), nullable=True)
    total_outgoing_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    total_outgoing_decimal: Mapped[str | None] = mapped_column(String(120), nullable=True)

    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    history_complete: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(256), nullable=False)
    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False)
    limitations_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class InvestigationWallet(Base):
    """Association linking a wallet profile to an investigation (and optional victim intake)."""

    __tablename__ = "investigation_wallets"
    __table_args__ = (
        UniqueConstraint(
            "investigation_id",
            "wallet_profile_id",
            name="uq_investigation_wallets_inv_wallet",
        ),
        Index("ix_investigation_wallets_inv", "investigation_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    investigation_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("investigations.id", ondelete="RESTRICT"), nullable=False
    )
    wallet_profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("wallet_profiles.id", ondelete="RESTRICT"), nullable=False
    )
    intake_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("victim_intake_submissions.id", ondelete="SET NULL"),
        nullable=True,
    )
    added_by_user_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
    )
    role_label: Mapped[str] = mapped_column(String(64), nullable=False, default="REPORTED_WALLET")
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class BlockchainTransaction(Base):
    """Normalized persisted blockchain transaction preserving UTXO vs EVM fields."""

    __tablename__ = "blockchain_transactions"
    __table_args__ = (
        UniqueConstraint("network", "tx_hash", name="uq_blockchain_tx_net_hash"),
        Index("ix_blockchain_tx_net_block", "network", "block_number"),
        Index("ix_blockchain_tx_from_to", "network", "from_address", "to_address"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    network: Mapped[str] = mapped_column(String(32), nullable=False)
    chain_model: Mapped[str] = mapped_column(String(32), nullable=False)
    tx_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    block_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    block_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    block_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    confirmation_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    from_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    to_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    native_symbol: Mapped[str] = mapped_column(String(16), nullable=False)
    value_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    value_decimal: Mapped[str | None] = mapped_column(String(120), nullable=True)
    fee_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    fee_decimal: Mapped[str | None] = mapped_column(String(120), nullable=True)

    gas_used: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    gas_price_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    nonce: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    receipt_status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNKNOWN")
    input_data_available: Mapped[bool | None] = mapped_column(Boolean, nullable=True)

    inputs_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    outputs_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)

    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(256), nullable=False)
    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False)
    limitations_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class TokenTransfer(Base):
    """Normalized ERC-20 token transfer record for supported EVM networks."""

    __tablename__ = "token_transfers"
    __table_args__ = (
        UniqueConstraint(
            "network", "tx_hash", "transfer_key", name="uq_token_transfers_net_tx_key"
        ),
        Index("ix_token_transfers_wallet_ts", "wallet_profile_id", "block_timestamp"),
        Index("ix_token_transfers_contract", "network", "token_contract_address"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    wallet_profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("wallet_profiles.id", ondelete="CASCADE"), nullable=False
    )
    network: Mapped[str] = mapped_column(String(32), nullable=False)
    tx_hash: Mapped[str] = mapped_column(String(128), nullable=False)
    transfer_key: Mapped[str] = mapped_column(String(128), nullable=False)
    token_contract_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    token_symbol: Mapped[str | None] = mapped_column(String(64), nullable=True)
    token_name: Mapped[str | None] = mapped_column(String(128), nullable=True)
    token_decimals: Mapped[int | None] = mapped_column(Integer, nullable=True)
    metadata_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    from_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    to_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    amount_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    amount_decimal: Mapped[str | None] = mapped_column(String(120), nullable=True)
    block_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    block_timestamp: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    log_index: Mapped[int | None] = mapped_column(Integer, nullable=True)

    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    source_reference: Mapped[str] = mapped_column(String(256), nullable=False)
    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False)
    limitations_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class CounterpartyRelationship(Base):
    """Observed direct counterparty interaction summary (identity stays UNKNOWN in Phase 07)."""

    __tablename__ = "counterparty_relationships"
    __table_args__ = (
        UniqueConstraint(
            "wallet_profile_id",
            "counterparty_address",
            name="uq_counterparty_wallet_addr",
        ),
        Index("ix_counterparty_wallet_txcount", "wallet_profile_id", "tx_count"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    wallet_profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("wallet_profiles.id", ondelete="CASCADE"), nullable=False
    )
    network: Mapped[str] = mapped_column(String(32), nullable=False)
    counterparty_address: Mapped[str] = mapped_column(String(128), nullable=False)
    identity_status: Mapped[str] = mapped_column(String(32), nullable=False, default="UNKNOWN")
    tx_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    incoming_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    outgoing_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    total_incoming_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    total_incoming_decimal: Mapped[str | None] = mapped_column(String(120), nullable=True)
    total_outgoing_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    total_outgoing_decimal: Mapped[str | None] = mapped_column(String(120), nullable=True)

    first_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    last_seen_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    related_tx_hashes_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )


class WalletActivityObservation(Base):
    """Deduplicated chronological activity event for a wallet profile."""

    __tablename__ = "wallet_activity_observations"
    __table_args__ = (
        UniqueConstraint(
            "wallet_profile_id",
            "observation_key",
            name="uq_wallet_activity_obs_key",
        ),
        Index("ix_wallet_activity_wallet_ts", "wallet_profile_id", "observed_at"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    wallet_profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("wallet_profiles.id", ondelete="CASCADE"), nullable=False
    )
    network: Mapped[str] = mapped_column(String(32), nullable=False)
    observation_key: Mapped[str] = mapped_column(String(200), nullable=False)
    event_type: Mapped[str] = mapped_column(String(48), nullable=False)
    tx_hash: Mapped[str | None] = mapped_column(String(128), nullable=True)
    counterparty_address: Mapped[str | None] = mapped_column(String(128), nullable=True)
    direction: Mapped[str] = mapped_column(String(16), nullable=False, default="UNKNOWN")
    asset_symbol: Mapped[str | None] = mapped_column(String(64), nullable=True)
    amount_raw: Mapped[str | None] = mapped_column(String(80), nullable=True)
    amount_decimal: Mapped[str | None] = mapped_column(String(120), nullable=True)
    confirmed: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    block_number: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    observed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    metadata_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class IntelligenceIndicator(Base):
    """Transparent, evidence-backed basic transaction indicator (NOT a fraud verdict)."""

    __tablename__ = "intelligence_indicators"
    __table_args__ = (
        UniqueConstraint(
            "wallet_profile_id",
            "indicator_type",
            "window_key",
            name="uq_intel_indicator_wallet_type_win",
        ),
        Index("ix_intel_indicator_wallet", "wallet_profile_id"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    wallet_profile_id: Mapped[str] = mapped_column(
        String(36), ForeignKey("wallet_profiles.id", ondelete="CASCADE"), nullable=False
    )
    network: Mapped[str] = mapped_column(String(32), nullable=False)
    indicator_type: Mapped[str] = mapped_column(String(64), nullable=False)
    window_key: Mapped[str] = mapped_column(String(64), nullable=False, default="observed")
    explanation: Mapped[str] = mapped_column(Text, nullable=False)
    supporting_tx_hashes_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    observations_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    limitations_json: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    data_source: Mapped[str] = mapped_column(String(64), nullable=False)
    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False, default="INFERRED")
    detected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )


class ProviderRetrievalLog(Base):
    """Audit & freshness record for every external blockchain intelligence fetch."""

    __tablename__ = "provider_retrieval_logs"
    __table_args__ = (Index("ix_provider_retrieval_net_addr", "network", "address_normalized"),)

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=_new_uuid)
    network: Mapped[str] = mapped_column(String(32), nullable=False)
    address_normalized: Mapped[str] = mapped_column(String(128), nullable=False)
    operation: Mapped[str] = mapped_column(String(64), nullable=False)
    provider_name: Mapped[str] = mapped_column(String(64), nullable=False)
    provenance_status: Mapped[str] = mapped_column(String(32), nullable=False)
    http_status: Mapped[int | None] = mapped_column(Integer, nullable=True)
    record_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    truncated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    error_detail: Mapped[str | None] = mapped_column(Text, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    retrieved_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utc_now
    )
