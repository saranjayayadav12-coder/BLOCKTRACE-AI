"""Blockstream Esplora REST API adapter for Bitcoin mainnet (UTXO model).

Official documentation reference:
- Base URL: https://blockstream.info/api (public read tier, rate-limited with HTTP 429)
- Endpoints: /blocks/tip/height, /blocks/tip/hash, /block/:hash,
  /address/:address, /tx/:txid
"""

import json
import time
from datetime import UTC, datetime
from typing import Any

import httpx
from apps.api.app.core.provenance import ChainModel, ChainNetwork, ProvenanceStatus
from apps.api.app.modules.intake.lifecycle import IdentifierVerificationStatus
from apps.api.app.modules.intake.validation import (
    validate_transaction_hash,
    validate_wallet_address,
)

from services.blockchain.errors import (
    InvalidBlockchainIdentifierError,
    ProviderInvalidResponseError,
    ProviderNotConfiguredError,
    UnsupportedNetworkError,
)
from services.blockchain.http import request_with_retry, validate_provider_base_url
from services.blockchain.models import (
    BitcoinAddressInfo,
    BitcoinAddressTxHistory,
    BitcoinTransaction,
    BitcoinTxInput,
    BitcoinTxOutput,
    NormalizedBlock,
    ProviderHealthStatus,
    ProviderMetadata,
    satoshis_to_btc_str,
)

PROVIDER_NAME = "blockstream_esplora"
_BTC_LIMITATIONS = [
    "Public Esplora tier enforces rate limits (HTTP 429).",
    "Blockchain data alone does not establish wallet ownership or exchange attribution.",
]


class BlockstreamBitcoinAdapter:
    """Async adapter for Blockstream Esplora Bitcoin mainnet API."""

    def __init__(
        self,
        *,
        base_url: str = "https://blockstream.info/api",
        enabled: bool = True,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        max_response_bytes: int = 2_097_152,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._enabled = enabled
        self._raw_base_url = base_url
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._max_response_bytes = max_response_bytes
        self._transport = transport

    @property
    def provider_name(self) -> str:
        return PROVIDER_NAME

    @property
    def is_configured(self) -> bool:
        return self._enabled and bool(self._raw_base_url.strip())

    def supports_network(self, network: ChainNetwork) -> bool:
        return network == ChainNetwork.BITCOIN

    def _require_ready(self, network: ChainNetwork) -> str:
        if not self.supports_network(network):
            raise UnsupportedNetworkError(
                f"{PROVIDER_NAME} does not support {network.value}.",
                provider=PROVIDER_NAME,
            )
        if not self.is_configured:
            raise ProviderNotConfiguredError(
                "Blockstream Bitcoin provider is disabled.",
                provider=PROVIDER_NAME,
            )
        return validate_provider_base_url(self._raw_base_url, provider=PROVIDER_NAME)

    async def _get_bytes(self, base: str, path: str) -> bytes:
        return await request_with_retry(
            "GET",
            f"{base}{path}",
            provider=PROVIDER_NAME,
            timeout_seconds=self._timeout,
            max_retries=self._max_retries,
            max_response_bytes=self._max_response_bytes,
            transport=self._transport,
        )

    async def _get_json(self, base: str, path: str) -> dict[str, Any]:
        raw = await self._get_bytes(base, path)
        try:
            parsed = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderInvalidResponseError(
                "Blockstream returned malformed JSON.",
                provider=PROVIDER_NAME,
            ) from exc
        if not isinstance(parsed, dict):
            raise ProviderInvalidResponseError(
                "Blockstream returned unexpected JSON shape.",
                provider=PROVIDER_NAME,
            )
        return parsed

    def _metadata(self, source_path: str) -> ProviderMetadata:
        return ProviderMetadata(
            provider_name=PROVIDER_NAME,
            network=ChainNetwork.BITCOIN,
            chain_model=ChainModel.BITCOIN_UTXO,
            retrieved_at=datetime.now(tz=UTC),
            source_reference=source_path,
            provenance_status=ProvenanceStatus.LIVE,
            limitations=list(_BTC_LIMITATIONS),
        )

    async def check_health(self) -> ProviderHealthStatus:
        checked_at = datetime.now(tz=UTC)
        if not self.is_configured:
            return ProviderHealthStatus(
                provider_name=PROVIDER_NAME,
                network=ChainNetwork.BITCOIN,
                chain_model=ChainModel.BITCOIN_UTXO,
                configured=False,
                reachable=False,
                provenance_status=ProvenanceStatus.UNAVAILABLE,
                checked_at=checked_at,
                detail="Provider is disabled (BLOCKSTREAM_ENABLED=false).",
            )
        start = time.monotonic()
        try:
            base = self._require_ready(ChainNetwork.BITCOIN)
            tip_raw = (await self._get_bytes(base, "/blocks/tip/height")).decode("utf-8").strip()
            height = int(tip_raw)
            latency = int((time.monotonic() - start) * 1000)
            return ProviderHealthStatus(
                provider_name=PROVIDER_NAME,
                network=ChainNetwork.BITCOIN,
                chain_model=ChainModel.BITCOIN_UTXO,
                configured=True,
                reachable=True,
                provenance_status=ProvenanceStatus.LIVE,
                latest_block_height=height,
                latency_ms=latency,
                checked_at=checked_at,
                detail="Live Bitcoin mainnet tip verified.",
            )
        except Exception as exc:
            return ProviderHealthStatus(
                provider_name=PROVIDER_NAME,
                network=ChainNetwork.BITCOIN,
                chain_model=ChainModel.BITCOIN_UTXO,
                configured=True,
                reachable=False,
                provenance_status=ProvenanceStatus.UNAVAILABLE,
                checked_at=checked_at,
                detail=str(exc) if str(exc) else f"Provider check failed ({type(exc).__name__}).",
            )

    async def get_latest_block(self) -> NormalizedBlock:
        base = self._require_ready(ChainNetwork.BITCOIN)
        tip_hash = (await self._get_bytes(base, "/blocks/tip/hash")).decode("utf-8").strip()
        if len(tip_hash) != 64:
            raise ProviderInvalidResponseError(
                "Blockstream returned an invalid tip block hash.",
                provider=PROVIDER_NAME,
            )
        data = await self._get_json(base, f"/block/{tip_hash}")
        try:
            height = int(data["height"])
            ts = int(data["timestamp"]) if data.get("timestamp") is not None else None
            return NormalizedBlock(
                metadata=self._metadata(f"/block/{tip_hash}"),
                block_height=height,
                block_hash=str(data["id"]),
                parent_hash=str(data["previousblockhash"])
                if data.get("previousblockhash")
                else None,
                timestamp=datetime.fromtimestamp(ts, tz=UTC) if ts is not None else None,
                tx_count=int(data["tx_count"]) if data.get("tx_count") is not None else None,
                size_bytes=int(data["size"]) if data.get("size") is not None else None,
                weight=int(data["weight"]) if data.get("weight") is not None else None,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderInvalidResponseError(
                "Blockstream block payload missing required fields.",
                provider=PROVIDER_NAME,
            ) from exc

    async def get_address_info(self, address: str) -> BitcoinAddressInfo:
        base = self._require_ready(ChainNetwork.BITCOIN)
        normalized, v_status = validate_wallet_address(ChainNetwork.BITCOIN, address)
        if v_status != IdentifierVerificationStatus.FORMAT_VALID or normalized is None:
            raise InvalidBlockchainIdentifierError(
                "Invalid Bitcoin address format.",
                provider=PROVIDER_NAME,
            )
        data = await self._get_json(base, f"/address/{normalized}")
        try:
            chain_stats = data["chain_stats"]
            mempool_stats = data["mempool_stats"]
            funded = int(chain_stats["funded_txo_sum"])
            spent = int(chain_stats["spent_txo_sum"])
            confirmed_sats = funded - spent
            mem_funded = int(mempool_stats["funded_txo_sum"])
            mem_spent = int(mempool_stats["spent_txo_sum"])
            mempool_delta = mem_funded - mem_spent
            return BitcoinAddressInfo(
                metadata=self._metadata(f"/address/{normalized}"),
                address=normalized,
                chain_tx_count=int(chain_stats["tx_count"]),
                mempool_tx_count=int(mempool_stats["tx_count"]),
                funded_txo_sum_sats=funded,
                spent_txo_sum_sats=spent,
                confirmed_balance_sats=confirmed_sats,
                confirmed_balance_btc=satoshis_to_btc_str(confirmed_sats),
                mempool_delta_sats=mempool_delta,
                mempool_delta_btc=satoshis_to_btc_str(mempool_delta),
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderInvalidResponseError(
                "Blockstream address payload missing required fields.",
                provider=PROVIDER_NAME,
            ) from exc

    async def get_transaction(self, txid: str) -> BitcoinTransaction:
        base = self._require_ready(ChainNetwork.BITCOIN)
        normalized, v_status = validate_transaction_hash(ChainNetwork.BITCOIN, txid)
        if v_status != IdentifierVerificationStatus.FORMAT_VALID or normalized is None:
            raise InvalidBlockchainIdentifierError(
                "Invalid Bitcoin transaction ID format (expected 64 hex chars).",
                provider=PROVIDER_NAME,
            )
        data = await self._get_json(base, f"/tx/{normalized}")
        try:
            status_obj = data.get("status") or {}
            confirmed = bool(status_obj.get("confirmed", False))
            bt = status_obj.get("block_time")
            fee_sats = int(data["fee"]) if data.get("fee") is not None else None

            inputs: list[BitcoinTxInput] = []
            for vin in data.get("vin", []):
                prevout = vin.get("prevout") or {}
                val = int(prevout["value"]) if prevout.get("value") is not None else None
                inputs.append(
                    BitcoinTxInput(
                        prev_txid=str(vin["txid"]) if vin.get("txid") else None,
                        prev_vout=int(vin["vout"]) if vin.get("vout") is not None else None,
                        is_coinbase=bool(vin.get("is_coinbase", False)),
                        address=str(prevout["scriptpubkey_address"])
                        if prevout.get("scriptpubkey_address")
                        else None,
                        value_sats=val,
                        value_btc=satoshis_to_btc_str(val) if val is not None else None,
                    )
                )

            outputs: list[BitcoinTxOutput] = []
            for idx, vout in enumerate(data.get("vout", [])):
                val = int(vout.get("value", 0))
                outputs.append(
                    BitcoinTxOutput(
                        index=idx,
                        address=str(vout["scriptpubkey_address"])
                        if vout.get("scriptpubkey_address")
                        else None,
                        script_type=str(vout["scriptpubkey_type"])
                        if vout.get("scriptpubkey_type")
                        else None,
                        value_sats=val,
                        value_btc=satoshis_to_btc_str(val),
                    )
                )

            return BitcoinTransaction(
                metadata=self._metadata(f"/tx/{normalized}"),
                txid=str(data["txid"]),
                confirmed=confirmed,
                block_height=int(status_obj["block_height"])
                if status_obj.get("block_height") is not None
                else None,
                block_hash=str(status_obj["block_hash"]) if status_obj.get("block_hash") else None,
                block_time=datetime.fromtimestamp(int(bt), tz=UTC) if bt is not None else None,
                fee_sats=fee_sats,
                fee_btc=satoshis_to_btc_str(fee_sats) if fee_sats is not None else None,
                size_bytes=int(data["size"]) if data.get("size") is not None else None,
                weight=int(data["weight"]) if data.get("weight") is not None else None,
                inputs=inputs,
                outputs=outputs,
            )
        except (KeyError, TypeError, ValueError) as exc:
            raise ProviderInvalidResponseError(
                "Blockstream transaction payload missing required fields.",
                provider=PROVIDER_NAME,
            ) from exc

    def _parse_tx_dict(self, data: dict[str, Any], source_ref: str) -> BitcoinTransaction:
        status_obj = data.get("status") or {}
        confirmed = bool(status_obj.get("confirmed", False))
        bt = status_obj.get("block_time")
        fee_sats = int(data["fee"]) if data.get("fee") is not None else None

        inputs: list[BitcoinTxInput] = []
        for vin in data.get("vin", []):
            prevout = vin.get("prevout") or {}
            val = int(prevout["value"]) if prevout.get("value") is not None else None
            inputs.append(
                BitcoinTxInput(
                    prev_txid=str(vin["txid"]) if vin.get("txid") else None,
                    prev_vout=int(vin["vout"]) if vin.get("vout") is not None else None,
                    is_coinbase=bool(vin.get("is_coinbase", False)),
                    address=str(prevout["scriptpubkey_address"])
                    if prevout.get("scriptpubkey_address")
                    else None,
                    value_sats=val,
                    value_btc=satoshis_to_btc_str(val) if val is not None else None,
                )
            )

        outputs: list[BitcoinTxOutput] = []
        for idx, vout in enumerate(data.get("vout", [])):
            val = int(vout.get("value", 0))
            outputs.append(
                BitcoinTxOutput(
                    index=idx,
                    address=str(vout["scriptpubkey_address"])
                    if vout.get("scriptpubkey_address")
                    else None,
                    script_type=str(vout["scriptpubkey_type"])
                    if vout.get("scriptpubkey_type")
                    else None,
                    value_sats=val,
                    value_btc=satoshis_to_btc_str(val),
                )
            )

        return BitcoinTransaction(
            metadata=self._metadata(source_ref),
            txid=str(data["txid"]),
            confirmed=confirmed,
            block_height=int(status_obj["block_height"])
            if status_obj.get("block_height") is not None
            else None,
            block_hash=str(status_obj["block_hash"]) if status_obj.get("block_hash") else None,
            block_time=datetime.fromtimestamp(int(bt), tz=UTC) if bt is not None else None,
            fee_sats=fee_sats,
            fee_btc=satoshis_to_btc_str(fee_sats) if fee_sats is not None else None,
            size_bytes=int(data["size"]) if data.get("size") is not None else None,
            weight=int(data["weight"]) if data.get("weight") is not None else None,
            inputs=inputs,
            outputs=outputs,
        )

    async def get_address_transactions(
        self,
        address: str,
        *,
        max_pages: int = 2,
    ) -> BitcoinAddressTxHistory:
        """Fetch bounded Bitcoin address tx history (Esplora returns up to 25 txs/page)."""
        base = self._require_ready(ChainNetwork.BITCOIN)
        normalized, v_status = validate_wallet_address(ChainNetwork.BITCOIN, address)
        if v_status != IdentifierVerificationStatus.FORMAT_VALID or normalized is None:
            raise InvalidBlockchainIdentifierError(
                "Invalid Bitcoin address format.",
                provider=PROVIDER_NAME,
            )

        bounded_pages = max(1, min(max_pages, 4))
        txs: list[BitcoinTransaction] = []
        seen_txids: set[str] = set()
        last_seen_txid: str | None = None
        pages_fetched = 0
        truncated = False

        for page in range(bounded_pages):
            path = (
                f"/address/{normalized}/txs"
                if last_seen_txid is None
                else f"/address/{normalized}/txs/chain/{last_seen_txid}"
            )
            raw = await self._get_bytes(base, path)
            try:
                parsed = json.loads(raw.decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError) as exc:
                raise ProviderInvalidResponseError(
                    "Blockstream returned malformed transaction list JSON.",
                    provider=PROVIDER_NAME,
                ) from exc
            if not isinstance(parsed, list):
                raise ProviderInvalidResponseError(
                    "Blockstream transaction list response was not a JSON array.",
                    provider=PROVIDER_NAME,
                )
            pages_fetched += 1
            if not parsed:
                break
            try:
                for item in parsed:
                    if not isinstance(item, dict):
                        continue
                    tx = self._parse_tx_dict(item, f"/tx/{item.get('txid', '')}")
                    if tx.txid not in seen_txids:
                        seen_txids.add(tx.txid)
                        txs.append(tx)
            except (KeyError, TypeError, ValueError) as exc:
                raise ProviderInvalidResponseError(
                    "Blockstream transaction list item missing required fields.",
                    provider=PROVIDER_NAME,
                ) from exc

            if len(parsed) < 25:
                break
            last_seen_txid = txs[-1].txid if txs else None
            if page == bounded_pages - 1:
                truncated = True

        limitations = list(_BTC_LIMITATIONS)
        if truncated:
            limitations.append(
                f"History truncated at {len(txs)} transactions "
                f"across {pages_fetched} Esplora pages."
            )
        return BitcoinAddressTxHistory(
            metadata=ProviderMetadata(
                provider_name=PROVIDER_NAME,
                network=ChainNetwork.BITCOIN,
                chain_model=ChainModel.BITCOIN_UTXO,
                retrieved_at=datetime.now(tz=UTC),
                source_reference=f"/address/{normalized}/txs",
                provenance_status=ProvenanceStatus.LIVE,
                limitations=limitations,
            ),
            address=normalized,
            transactions=txs,
            pages_fetched=pages_fetched,
            truncated=truncated,
        )
