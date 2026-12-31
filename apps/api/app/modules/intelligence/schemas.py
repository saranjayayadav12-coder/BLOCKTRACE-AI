"""Pydantic v2 schemas for Phase 07 Wallet & Transaction Intelligence endpoints."""

from datetime import datetime
from typing import Any

from apps.api.app.core.provenance import ChainModel, ChainNetwork, ProvenanceStatus
from pydantic import BaseModel, ConfigDict, Field


class WalletProfileResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    network: ChainNetwork
    chain_model: ChainModel
    address_original: str
    address_normalized: str
    validation_status: str
    native_symbol: str
    balance_raw: str | None = None
    balance_decimal: str | None = None
    balance_status: str
    tx_count: int | None = None
    incoming_tx_count: int
    outgoing_tx_count: int
    total_incoming_raw: str | None = None
    total_incoming_decimal: str | None = None
    total_outgoing_raw: str | None = None
    total_outgoing_decimal: str | None = None
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    history_complete: bool
    provider_name: str
    source_reference: str
    provenance_status: ProvenanceStatus
    limitations: list[str] = Field(default_factory=list)
    retrieved_at: datetime
    updated_at: datetime
    cached: bool = False


class NormalizedTransactionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    network: ChainNetwork
    chain_model: ChainModel
    tx_hash: str
    block_number: int | None = None
    block_hash: str | None = None
    block_timestamp: datetime | None = None
    confirmed: bool
    confirmation_count: int | None = None
    from_address: str | None = None
    to_address: str | None = None
    native_symbol: str
    value_raw: str | None = None
    value_decimal: str | None = None
    fee_raw: str | None = None
    fee_decimal: str | None = None
    gas_used: int | None = None
    gas_price_raw: str | None = None
    nonce: int | None = None
    receipt_status: str
    input_data_available: bool | None = None
    inputs: list[dict[str, Any]] = Field(default_factory=list)
    outputs: list[dict[str, Any]] = Field(default_factory=list)
    provider_name: str
    source_reference: str
    provenance_status: ProvenanceStatus
    limitations: list[str] = Field(default_factory=list)
    retrieved_at: datetime


class TokenTransferResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    network: ChainNetwork
    tx_hash: str
    transfer_key: str
    token_contract_address: str | None = None
    token_symbol: str | None = None
    token_name: str | None = None
    token_decimals: int | None = None
    metadata_verified: bool
    from_address: str | None = None
    to_address: str | None = None
    amount_raw: str | None = None
    amount_decimal: str | None = None
    block_number: int | None = None
    block_timestamp: datetime | None = None
    log_index: int | None = None
    provider_name: str
    source_reference: str
    provenance_status: ProvenanceStatus
    limitations: list[str] = Field(default_factory=list)
    retrieved_at: datetime


class CounterpartyResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    network: ChainNetwork
    counterparty_address: str
    identity_status: str
    tx_count: int
    incoming_count: int
    outgoing_count: int
    total_incoming_raw: str | None = None
    total_incoming_decimal: str | None = None
    total_outgoing_raw: str | None = None
    total_outgoing_decimal: str | None = None
    first_seen_at: datetime | None = None
    last_seen_at: datetime | None = None
    related_tx_hashes: list[str] = Field(default_factory=list)
    provenance_status: ProvenanceStatus
    provider_name: str
    updated_at: datetime


class TimelineEntryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    network: ChainNetwork
    observation_key: str
    event_type: str
    tx_hash: str | None = None
    counterparty_address: str | None = None
    direction: str
    asset_symbol: str | None = None
    amount_raw: str | None = None
    amount_decimal: str | None = None
    confirmed: bool
    block_number: int | None = None
    observed_at: datetime | None = None
    provenance_status: ProvenanceStatus
    provider_name: str
    metadata: dict[str, Any] = Field(default_factory=dict)


class IndicatorResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    network: ChainNetwork
    indicator_type: str
    window_key: str
    explanation: str
    supporting_tx_hashes: list[str] = Field(default_factory=list)
    observations: dict[str, Any] = Field(default_factory=dict)
    limitations: list[str] = Field(default_factory=list)
    data_source: str
    provenance_status: ProvenanceStatus
    detected_at: datetime


class PaginatedTransactionsResponse(BaseModel):
    items: list[NormalizedTransactionResponse]
    total: int
    limit: int
    offset: int
    history_complete: bool
    limitations: list[str] = Field(default_factory=list)


class PaginatedTransfersResponse(BaseModel):
    items: list[TokenTransferResponse]
    total: int
    limit: int
    offset: int
    supported: bool
    limitations: list[str] = Field(default_factory=list)


class PaginatedCounterpartiesResponse(BaseModel):
    items: list[CounterpartyResponse]
    total: int
    limit: int
    offset: int


class PaginatedTimelineResponse(BaseModel):
    items: list[TimelineEntryResponse]
    total: int
    limit: int
    offset: int


class IndicatorsListResponse(BaseModel):
    items: list[IndicatorResponse]
    total: int
    disclaimer: str = (
        "Indicators reflect observed on-chain patterns only and do not constitute "
        "proof of fraud, illicit activity, or wallet ownership."
    )


class LinkInvestigationWalletRequest(BaseModel):
    network: ChainNetwork
    address: str = Field(..., min_length=10, max_length=128)
    intake_id: str | None = Field(default=None, max_length=36)
    role_label: str = Field(default="REPORTED_WALLET", min_length=2, max_length=64)
    notes: str | None = Field(default=None, max_length=1000)


class InvestigationWalletResponse(BaseModel):
    id: str
    investigation_id: str
    wallet_profile_id: str
    intake_id: str | None = None
    added_by_user_id: str
    role_label: str
    notes: str | None = None
    created_at: datetime
    wallet: WalletProfileResponse
