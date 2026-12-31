"""Normalized blockchain domain models preserving UTXO vs EVM semantics.

Design rules:
- Financial amounts use exact integers (satoshis / wei) and Decimal string
  representations — NEVER binary floating-point arithmetic.
- Every record carries ProviderMetadata using canonical ProvenanceStatus.
- Raw third-party payloads are not blindly persisted or echoed to callers.
"""

from datetime import datetime
from decimal import Decimal
from typing import Literal

from apps.api.app.core.provenance import ChainModel, ChainNetwork, ProvenanceStatus
from pydantic import BaseModel, ConfigDict, Field

NORMALIZATION_VERSION = "1.0.0"

SATOSHIS_PER_BTC = Decimal("100000000")
WEI_PER_ETHER = Decimal("1000000000000000000")


def satoshis_to_btc_str(satoshis: int) -> str:
    """Format an exact integer satoshi value as a normalized decimal BTC string."""
    value = Decimal(satoshis) / SATOSHIS_PER_BTC
    return format(value.normalize(), "f") if value != 0 else "0"


def wei_to_native_str(wei: int) -> str:
    """Format an exact integer wei value as a normalized decimal native-coin string."""
    value = Decimal(wei) / WEI_PER_ETHER
    return format(value.normalize(), "f") if value != 0 else "0"


class ProviderMetadata(BaseModel):
    """Mandatory provenance envelope attached to every retrieved blockchain record."""

    model_config = ConfigDict(frozen=True)

    provider_name: str
    network: ChainNetwork
    chain_model: ChainModel
    retrieved_at: datetime
    source_reference: str
    provenance_status: ProvenanceStatus
    limitations: list[str] = Field(default_factory=list)
    normalization_version: str = NORMALIZATION_VERSION


class SupportedNetworkInfo(BaseModel):
    """Public metadata describing a target network and its provider configuration state."""

    network: ChainNetwork
    chain_model: ChainModel
    native_symbol: str
    chain_id: int | None = None
    provider_name: str
    enabled: bool
    configured: bool
    provenance_status: ProvenanceStatus
    status_detail: str


class ProviderHealthStatus(BaseModel):
    """Result of an actual connectivity probe against an external blockchain provider."""

    provider_name: str
    network: ChainNetwork
    chain_model: ChainModel
    configured: bool
    reachable: bool
    provenance_status: ProvenanceStatus
    latest_block_height: int | None = None
    latency_ms: int | None = None
    checked_at: datetime
    detail: str


class NormalizedBlock(BaseModel):
    """Normalized block summary preserving optional chain-specific fields."""

    metadata: ProviderMetadata
    block_height: int
    block_hash: str
    parent_hash: str | None = None
    timestamp: datetime | None = None
    tx_count: int | None = None
    size_bytes: int | None = None
    weight: int | None = None
    gas_used: int | None = None
    gas_limit: int | None = None


class BitcoinAddressInfo(BaseModel):
    """Bitcoin UTXO-model address statistics retrieved from an Esplora indexer."""

    metadata: ProviderMetadata
    address: str
    chain_tx_count: int
    mempool_tx_count: int
    funded_txo_sum_sats: int
    spent_txo_sum_sats: int
    confirmed_balance_sats: int
    confirmed_balance_btc: str
    mempool_delta_sats: int
    mempool_delta_btc: str


class BitcoinTxInput(BaseModel):
    """Normalized Bitcoin transaction input."""

    prev_txid: str | None = None
    prev_vout: int | None = None
    is_coinbase: bool = False
    address: str | None = None
    value_sats: int | None = None
    value_btc: str | None = None


class BitcoinTxOutput(BaseModel):
    """Normalized Bitcoin transaction output."""

    index: int
    address: str | None = None
    script_type: str | None = None
    value_sats: int
    value_btc: str


class BitcoinTransaction(BaseModel):
    """Normalized Bitcoin UTXO transaction preserving input/output semantics."""

    metadata: ProviderMetadata
    txid: str
    confirmed: bool
    block_height: int | None = None
    block_hash: str | None = None
    block_time: datetime | None = None
    fee_sats: int | None = None
    fee_btc: str | None = None
    size_bytes: int | None = None
    weight: int | None = None
    inputs: list[BitcoinTxInput] = Field(default_factory=list)
    outputs: list[BitcoinTxOutput] = Field(default_factory=list)


class EvmAddressInfo(BaseModel):
    """EVM account-model native balance summary retrieved via JSON-RPC."""

    metadata: ProviderMetadata
    chain_id: int
    native_symbol: str
    address: str
    balance_wei: str
    balance_native: str
    block_tag: str = "latest"


class EvmTransaction(BaseModel):
    """Normalized EVM account-model transaction and optional receipt summary."""

    metadata: ProviderMetadata
    chain_id: int
    native_symbol: str
    tx_hash: str
    from_address: str
    to_address: str | None = None
    value_wei: str
    value_native: str
    nonce: int
    gas_limit: int
    gas_price_wei: str | None = None
    block_number: int | None = None
    block_hash: str | None = None
    transaction_index: int | None = None
    receipt_status: Literal["SUCCESS", "REVERTED", "PENDING", "UNKNOWN"] = "UNKNOWN"
    gas_used: int | None = None
    effective_gas_price_wei: str | None = None
    contract_created: str | None = None


class EvmAssetTransfer(BaseModel):
    """Normalized transfer record returned by Alchemy alchemy_getAssetTransfers."""

    metadata: ProviderMetadata
    chain_id: int
    unique_id: str
    category: Literal["external", "erc20"]
    tx_hash: str
    from_address: str | None = None
    to_address: str | None = None
    asset_symbol: str | None = None
    token_contract_address: str | None = None
    token_decimals: int | None = None
    raw_value_hex: str | None = None
    amount_raw: str | None = None
    amount_decimal: str | None = None
    block_number: int | None = None
    block_timestamp: datetime | None = None
    metadata_verified: bool = False


class BitcoinAddressTxHistory(BaseModel):
    """Bounded Esplora transaction history response for a Bitcoin address."""

    metadata: ProviderMetadata
    address: str
    transactions: list[BitcoinTransaction] = Field(default_factory=list)
    pages_fetched: int = 0
    truncated: bool = False


class EvmAssetTransferHistory(BaseModel):
    """Bounded Alchemy asset-transfer history response for an EVM address."""

    metadata: ProviderMetadata
    chain_id: int
    address: str
    transfers: list[EvmAssetTransfer] = Field(default_factory=list)
    truncated: bool = False
