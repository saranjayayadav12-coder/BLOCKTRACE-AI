"""Alchemy JSON-RPC adapter for EVM networks (Ethereum, Polygon, BSC, Arbitrum).

Official documentation reference:
- Endpoint format: https://<subdomain>.g.alchemy.com/v2/<ALCHEMY_API_KEY>
- Verified chain IDs: ethereum=1, polygon=137, bsc=56, arbitrum=42161
- Security: Never logs or exposes the API key or full RPC URL in error messages.
"""

import json
import time
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any, Literal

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
    ProviderRateLimitError,
    ProviderUnavailableError,
    ResourceNotFoundError,
    UnsupportedNetworkError,
)
from services.blockchain.http import request_with_retry, validate_provider_base_url
from services.blockchain.models import (
    EvmAddressInfo,
    EvmAssetTransfer,
    EvmAssetTransferHistory,
    EvmTransaction,
    NormalizedBlock,
    ProviderHealthStatus,
    ProviderMetadata,
    wei_to_native_str,
)

PROVIDER_NAME = "alchemy_evm_rpc"

EVM_CHAIN_CONFIG: dict[ChainNetwork, tuple[str, int, str]] = {
    ChainNetwork.ETHEREUM: ("eth-mainnet", 1, "ETH"),
    ChainNetwork.POLYGON: ("polygon-mainnet", 137, "POL"),
    ChainNetwork.BSC: ("bnb-mainnet", 56, "BNB"),
    ChainNetwork.ARBITRUM: ("arb-mainnet", 42161, "ETH"),
}

_EVM_LIMITATIONS = [
    "Requires configured ALCHEMY_API_KEY; throughput governed by Compute Units (CU/s).",
    "Native JSON-RPC balance/tx retrieval does not prove exchange attribution or ERC-20 flows.",
]


def _parse_hex_int(value: Any, *, field: str) -> int:
    if not isinstance(value, str) or not value.startswith("0x"):
        raise ProviderInvalidResponseError(
            f"Alchemy RPC field '{field}' is not a valid hex quantity.",
            provider=PROVIDER_NAME,
        )
    try:
        return int(value, 16)
    except ValueError as exc:
        raise ProviderInvalidResponseError(
            f"Alchemy RPC field '{field}' could not be parsed as integer.",
            provider=PROVIDER_NAME,
        ) from exc


class AlchemyEvmAdapter:
    """Async JSON-RPC adapter for Alchemy-backed EVM mainnet networks."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        enabled: bool = True,
        timeout_seconds: float = 10.0,
        max_retries: int = 2,
        max_response_bytes: int = 2_097_152,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._api_key = api_key.strip() if api_key else ""
        self._enabled = enabled
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._max_response_bytes = max_response_bytes
        self._transport = transport

    @property
    def provider_name(self) -> str:
        return PROVIDER_NAME

    @property
    def is_configured(self) -> bool:
        return self._enabled and bool(self._api_key)

    def supports_network(self, network: ChainNetwork) -> bool:
        return network in EVM_CHAIN_CONFIG

    def _endpoint(self, network: ChainNetwork) -> tuple[str, int, str, str]:
        if network not in EVM_CHAIN_CONFIG:
            raise UnsupportedNetworkError(
                f"{PROVIDER_NAME} does not support {network.value}.",
                provider=PROVIDER_NAME,
            )
        if not self._enabled:
            raise ProviderNotConfiguredError(
                "Alchemy EVM provider is disabled (ALCHEMY_ENABLED=false).",
                provider=PROVIDER_NAME,
            )
        if not self._api_key:
            raise ProviderNotConfiguredError(
                "ALCHEMY_API_KEY is not configured.",
                provider=PROVIDER_NAME,
            )
        subdomain, chain_id, symbol = EVM_CHAIN_CONFIG[network]
        base = validate_provider_base_url(
            f"https://{subdomain}.g.alchemy.com/v2",
            provider=PROVIDER_NAME,
        )
        # Never log or return this full URL because it contains the API key.
        return f"{base}/{self._api_key}", chain_id, symbol, subdomain

    async def _rpc_call(
        self,
        network: ChainNetwork,
        method: str,
        params: list[Any],
    ) -> Any:
        url, _, _, _ = self._endpoint(network)
        payload = {"jsonrpc": "2.0", "id": 1, "method": method, "params": params}
        raw = await request_with_retry(
            "POST",
            url,
            provider=PROVIDER_NAME,
            timeout_seconds=self._timeout,
            max_retries=self._max_retries,
            max_response_bytes=self._max_response_bytes,
            json_body=payload,
            transport=self._transport,
        )
        try:
            body = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise ProviderInvalidResponseError(
                "Alchemy RPC returned malformed JSON.",
                provider=PROVIDER_NAME,
            ) from exc
        if not isinstance(body, dict):
            raise ProviderInvalidResponseError(
                "Alchemy RPC returned unexpected payload shape.",
                provider=PROVIDER_NAME,
            )
        if "error" in body and body["error"] is not None:
            err = body["error"]
            code = err.get("code") if isinstance(err, dict) else "unknown"
            if code == 429:
                raise ProviderRateLimitError(
                    "Alchemy RPC rate limit exceeded.",
                    provider=PROVIDER_NAME,
                )
            raise ProviderUnavailableError(
                f"Alchemy RPC error (method={method}, code={code}).",
                provider=PROVIDER_NAME,
            )
        return body.get("result")

    async def _verify_chain_id(self, network: ChainNetwork, expected_chain_id: int) -> None:
        result = await self._rpc_call(network, "eth_chainId", [])
        actual = _parse_hex_int(result, field="eth_chainId")
        if actual != expected_chain_id:
            raise ProviderInvalidResponseError(
                f"Chain ID mismatch for {network.value}: "
                f"expected {expected_chain_id}, got {actual}.",
                provider=PROVIDER_NAME,
            )

    def _metadata(self, network: ChainNetwork, source_ref: str) -> ProviderMetadata:
        return ProviderMetadata(
            provider_name=PROVIDER_NAME,
            network=network,
            chain_model=ChainModel.EVM_ACCOUNT,
            retrieved_at=datetime.now(tz=UTC),
            source_reference=source_ref,
            provenance_status=ProvenanceStatus.LIVE,
            limitations=list(_EVM_LIMITATIONS),
        )

    async def check_health(self, network: ChainNetwork) -> ProviderHealthStatus:
        checked_at = datetime.now(tz=UTC)
        if not self.is_configured:
            return ProviderHealthStatus(
                provider_name=PROVIDER_NAME,
                network=network,
                chain_model=ChainModel.EVM_ACCOUNT,
                configured=False,
                reachable=False,
                provenance_status=ProvenanceStatus.UNAVAILABLE,
                checked_at=checked_at,
                detail="ALCHEMY_API_KEY is not configured.",
            )
        start = time.monotonic()
        try:
            _, expected_chain_id, _, _ = self._endpoint(network)
            await self._verify_chain_id(network, expected_chain_id)
            block_hex = await self._rpc_call(network, "eth_blockNumber", [])
            height = _parse_hex_int(block_hex, field="eth_blockNumber")
            latency = int((time.monotonic() - start) * 1000)
            return ProviderHealthStatus(
                provider_name=PROVIDER_NAME,
                network=network,
                chain_model=ChainModel.EVM_ACCOUNT,
                configured=True,
                reachable=True,
                provenance_status=ProvenanceStatus.LIVE,
                latest_block_height=height,
                latency_ms=latency,
                checked_at=checked_at,
                detail=f"Live {network.value} JSON-RPC verified (chain_id={expected_chain_id}).",
            )
        except Exception as exc:
            return ProviderHealthStatus(
                provider_name=PROVIDER_NAME,
                network=network,
                chain_model=ChainModel.EVM_ACCOUNT,
                configured=True,
                reachable=False,
                provenance_status=ProvenanceStatus.UNAVAILABLE,
                checked_at=checked_at,
                detail=str(exc) if str(exc) else f"Provider check failed ({type(exc).__name__}).",
            )

    async def get_latest_block(self, network: ChainNetwork) -> NormalizedBlock:
        _, chain_id, _, _ = self._endpoint(network)
        await self._verify_chain_id(network, chain_id)
        data = await self._rpc_call(network, "eth_getBlockByNumber", ["latest", False])
        if not isinstance(data, dict):
            raise ResourceNotFoundError(
                f"Latest block unavailable on {network.value}.",
                provider=PROVIDER_NAME,
            )
        height = _parse_hex_int(data.get("number"), field="block.number")
        ts = _parse_hex_int(data.get("timestamp"), field="block.timestamp")
        txs = data.get("transactions")
        return NormalizedBlock(
            metadata=self._metadata(network, f"rpc:eth_getBlockByNumber({hex(height)})"),
            block_height=height,
            block_hash=str(data.get("hash", "")),
            parent_hash=str(data["parentHash"]) if data.get("parentHash") else None,
            timestamp=datetime.fromtimestamp(ts, tz=UTC),
            tx_count=len(txs) if isinstance(txs, list) else None,
            size_bytes=_parse_hex_int(data["size"], field="block.size")
            if data.get("size")
            else None,
            gas_used=_parse_hex_int(data["gasUsed"], field="block.gasUsed")
            if data.get("gasUsed")
            else None,
            gas_limit=_parse_hex_int(data["gasLimit"], field="block.gasLimit")
            if data.get("gasLimit")
            else None,
        )

    async def get_address_info(self, network: ChainNetwork, address: str) -> EvmAddressInfo:
        _, chain_id, symbol, _ = self._endpoint(network)
        normalized, v_status = validate_wallet_address(network, address)
        if v_status != IdentifierVerificationStatus.FORMAT_VALID or normalized is None:
            raise InvalidBlockchainIdentifierError(
                f"Invalid {network.value} address format.",
                provider=PROVIDER_NAME,
            )
        await self._verify_chain_id(network, chain_id)
        bal_hex = await self._rpc_call(network, "eth_getBalance", [normalized, "latest"])
        balance_wei = _parse_hex_int(bal_hex, field="eth_getBalance")
        return EvmAddressInfo(
            metadata=self._metadata(network, f"rpc:eth_getBalance({normalized})"),
            chain_id=chain_id,
            native_symbol=symbol,
            address=normalized,
            balance_wei=str(balance_wei),
            balance_native=wei_to_native_str(balance_wei),
            block_tag="latest",
        )

    async def get_transaction(self, network: ChainNetwork, tx_hash: str) -> EvmTransaction:
        _, chain_id, symbol, _ = self._endpoint(network)
        normalized, v_status = validate_transaction_hash(network, tx_hash)
        if v_status != IdentifierVerificationStatus.FORMAT_VALID or normalized is None:
            raise InvalidBlockchainIdentifierError(
                f"Invalid {network.value} transaction hash format (expected 0x + 64 hex chars).",
                provider=PROVIDER_NAME,
            )
        await self._verify_chain_id(network, chain_id)
        tx = await self._rpc_call(network, "eth_getTransactionByHash", [normalized])
        if not isinstance(tx, dict):
            raise ResourceNotFoundError(
                f"Transaction not found on {network.value}.",
                provider=PROVIDER_NAME,
            )
        receipt = await self._rpc_call(network, "eth_getTransactionReceipt", [normalized])

        value_wei = _parse_hex_int(tx.get("value", "0x0"), field="tx.value")
        receipt_status: Literal["SUCCESS", "REVERTED", "PENDING", "UNKNOWN"] = "PENDING"
        gas_used: int | None = None
        effective_gas_price_wei: str | None = None
        contract_created: str | None = None
        if isinstance(receipt, dict):
            st = receipt.get("status")
            if st == "0x1":
                receipt_status = "SUCCESS"
            elif st == "0x0":
                receipt_status = "REVERTED"
            else:
                receipt_status = "UNKNOWN"
            if receipt.get("gasUsed"):
                gas_used = _parse_hex_int(receipt["gasUsed"], field="receipt.gasUsed")
            if receipt.get("effectiveGasPrice"):
                effective_gas_price_wei = str(
                    _parse_hex_int(receipt["effectiveGasPrice"], field="receipt.effectiveGasPrice")
                )
            if receipt.get("contractAddress"):
                contract_created = str(receipt["contractAddress"])

        return EvmTransaction(
            metadata=self._metadata(network, f"rpc:eth_getTransactionByHash({normalized})"),
            chain_id=chain_id,
            native_symbol=symbol,
            tx_hash=str(tx.get("hash", normalized)),
            from_address=str(tx.get("from", "")),
            to_address=str(tx["to"]) if tx.get("to") else None,
            value_wei=str(value_wei),
            value_native=wei_to_native_str(value_wei),
            nonce=_parse_hex_int(tx.get("nonce", "0x0"), field="tx.nonce"),
            gas_limit=_parse_hex_int(tx.get("gas", "0x0"), field="tx.gas"),
            gas_price_wei=str(_parse_hex_int(tx["gasPrice"], field="tx.gasPrice"))
            if tx.get("gasPrice")
            else None,
            block_number=_parse_hex_int(tx["blockNumber"], field="tx.blockNumber")
            if tx.get("blockNumber")
            else None,
            block_hash=str(tx["blockHash"]) if tx.get("blockHash") else None,
            transaction_index=_parse_hex_int(tx["transactionIndex"], field="tx.transactionIndex")
            if tx.get("transactionIndex")
            else None,
            receipt_status=receipt_status,
            gas_used=gas_used,
            effective_gas_price_wei=effective_gas_price_wei,
            contract_created=contract_created,
        )

    async def get_asset_transfers(
        self,
        network: ChainNetwork,
        address: str,
        *,
        direction: Literal["from", "to"] = "from",
        categories: list[Literal["external", "erc20"]] | None = None,
        max_count: int = 25,
    ) -> EvmAssetTransferHistory:
        """Fetch bounded EVM asset transfers via Alchemy's `alchemy_getAssetTransfers`."""
        _, chain_id, _, _ = self._endpoint(network)
        normalized, v_status = validate_wallet_address(network, address)
        if v_status != IdentifierVerificationStatus.FORMAT_VALID or normalized is None:
            raise InvalidBlockchainIdentifierError(
                f"Invalid {network.value} address format.",
                provider=PROVIDER_NAME,
            )
        await self._verify_chain_id(network, chain_id)
        bounded_count = max(1, min(max_count, 50))
        cats = categories if categories else ["external", "erc20"]
        params: dict[str, Any] = {
            "fromBlock": "0x0",
            "toBlock": "latest",
            "category": cats,
            "withMetadata": True,
            "excludeZeroValue": False,
            "maxCount": hex(bounded_count),
            "order": "desc",
        }
        if direction == "from":
            params["fromAddress"] = normalized
        else:
            params["toAddress"] = normalized

        result = await self._rpc_call(network, "alchemy_getAssetTransfers", [params])
        if not isinstance(result, dict):
            raise ProviderInvalidResponseError(
                "Alchemy asset transfers payload was not a JSON object.",
                provider=PROVIDER_NAME,
            )
        raw_transfers = result.get("transfers")
        if not isinstance(raw_transfers, list):
            raise ProviderInvalidResponseError(
                "Alchemy asset transfers response missing 'transfers' list.",
                provider=PROVIDER_NAME,
            )
        truncated = bool(result.get("pageKey"))
        limitations = list(_EVM_LIMITATIONS)
        if truncated:
            limitations.append(
                f"History truncated at {len(raw_transfers)} {direction} transfers "
                f"(maxCount={bounded_count})."
            )

        transfers: list[EvmAssetTransfer] = []
        for idx, item in enumerate(raw_transfers):
            if not isinstance(item, dict):
                continue
            tx_hash = item.get("hash")
            if not isinstance(tx_hash, str) or not tx_hash:
                continue
            cat_raw = item.get("category")
            cat: Literal["external", "erc20"] = "erc20" if cat_raw == "erc20" else "external"
            raw_contract_obj = item.get("rawContract")
            raw_contract: dict[str, Any] = (
                raw_contract_obj if isinstance(raw_contract_obj, dict) else {}
            )
            raw_val_hex = (
                str(raw_contract["value"])
                if isinstance(raw_contract.get("value"), str)
                and raw_contract["value"].startswith("0x")
                else None
            )
            decimals_val: int | None = None
            dec_raw = raw_contract.get("decimal")
            if isinstance(dec_raw, str) and dec_raw.startswith("0x"):
                try:
                    decimals_val = int(dec_raw, 16)
                except ValueError:
                    decimals_val = None
            elif isinstance(dec_raw, int) and not isinstance(dec_raw, bool):
                decimals_val = dec_raw

            amount_raw: str | None = None
            amount_decimal: str | None = None
            if raw_val_hex is not None:
                try:
                    raw_int = int(raw_val_hex, 16)
                    amount_raw = str(raw_int)
                    if decimals_val is not None and 0 <= decimals_val <= 36:
                        scale = Decimal(10) ** decimals_val
                        dec_val = Decimal(raw_int) / scale
                        amount_decimal = format(dec_val.normalize(), "f") if dec_val != 0 else "0"
                except ValueError:
                    amount_raw = None

            block_num: int | None = None
            if isinstance(item.get("blockNum"), str) and item["blockNum"].startswith("0x"):
                try:
                    block_num = int(item["blockNum"], 16)
                except ValueError:
                    block_num = None

            block_ts: datetime | None = None
            meta_obj = item.get("metadata")
            meta: dict[str, Any] = meta_obj if isinstance(meta_obj, dict) else {}
            raw_ts = meta.get("blockTimestamp")
            if isinstance(raw_ts, str) and raw_ts:
                try:
                    block_ts = datetime.fromisoformat(raw_ts.replace("Z", "+00:00"))
                except ValueError:
                    block_ts = None

            contract_addr = (
                str(raw_contract["address"])
                if isinstance(raw_contract.get("address"), str) and raw_contract["address"]
                else None
            )
            asset_sym = (
                str(item["asset"]).strip()
                if isinstance(item.get("asset"), str) and item["asset"].strip()
                else None
            )
            unique_id = (
                str(item["uniqueId"])
                if isinstance(item.get("uniqueId"), str) and item["uniqueId"]
                else f"{direction}:{tx_hash}:{idx}"
            )
            transfers.append(
                EvmAssetTransfer(
                    metadata=ProviderMetadata(
                        provider_name=PROVIDER_NAME,
                        network=network,
                        chain_model=ChainModel.EVM_ACCOUNT,
                        retrieved_at=datetime.now(tz=UTC),
                        source_reference=f"rpc:alchemy_getAssetTransfers({direction},{normalized})",
                        provenance_status=ProvenanceStatus.LIVE,
                        limitations=list(limitations),
                    ),
                    chain_id=chain_id,
                    unique_id=unique_id,
                    category=cat,
                    tx_hash=tx_hash,
                    from_address=str(item["from"]) if item.get("from") else None,
                    to_address=str(item["to"]) if item.get("to") else None,
                    asset_symbol=asset_sym,
                    token_contract_address=contract_addr,
                    token_decimals=decimals_val,
                    raw_value_hex=raw_val_hex,
                    amount_raw=amount_raw,
                    amount_decimal=amount_decimal,
                    block_number=block_num,
                    block_timestamp=block_ts,
                    metadata_verified=bool(asset_sym and decimals_val is not None),
                )
            )

        return EvmAssetTransferHistory(
            metadata=ProviderMetadata(
                provider_name=PROVIDER_NAME,
                network=network,
                chain_model=ChainModel.EVM_ACCOUNT,
                retrieved_at=datetime.now(tz=UTC),
                source_reference=f"rpc:alchemy_getAssetTransfers({direction},{normalized})",
                provenance_status=ProvenanceStatus.LIVE,
                limitations=limitations,
            ),
            chain_id=chain_id,
            address=normalized,
            transfers=transfers,
            truncated=truncated,
        )
