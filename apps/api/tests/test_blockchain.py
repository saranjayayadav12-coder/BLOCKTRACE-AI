"""Unit tests for Phase 06 blockchain provider adapters, normalization, and API."""

import json
from collections.abc import AsyncIterator
from unittest.mock import patch

import httpx
import pytest
from apps.api.app.core.config import get_settings
from apps.api.app.core.provenance import ChainModel, ChainNetwork, ProvenanceStatus
from apps.api.app.db.base import Base
from apps.api.app.db.session import get_db_session
from apps.api.app.main import create_app
from apps.api.app.modules.auth.models import UserRole
from apps.api.app.modules.auth.service import create_user
from fastapi.testclient import TestClient
from services.blockchain.alchemy_evm import AlchemyEvmAdapter
from services.blockchain.blockstream import BlockstreamBitcoinAdapter
from services.blockchain.errors import (
    InvalidBlockchainIdentifierError,
    ProviderInvalidResponseError,
    ProviderNotConfiguredError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ResourceNotFoundError,
)
from services.blockchain.http import validate_provider_base_url
from services.blockchain.models import satoshis_to_btc_str, wei_to_native_str
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def test_exact_decimal_conversions() -> None:
    assert satoshis_to_btc_str(0) == "0"
    assert satoshis_to_btc_str(1) == "0.00000001"
    assert satoshis_to_btc_str(100_000_000) == "1"
    assert satoshis_to_btc_str(123_456_789) == "1.23456789"
    assert wei_to_native_str(0) == "0"
    assert wei_to_native_str(1) == "0.000000000000000001"
    assert wei_to_native_str(10**18) == "1"
    assert wei_to_native_str(1_500_000_000_000_000_000) == "1.5"


def test_ssrf_url_validation_rejects_unsafe_urls() -> None:
    assert validate_provider_base_url("https://blockstream.info/api/", provider="test") == (
        "https://blockstream.info/api"
    )
    for bad in [
        "http://blockstream.info/api",
        "https://localhost/api",
        "https://127.0.0.1/api",
        "https://169.254.169.254/latest/meta-data",
        "https://10.0.0.1/api",
    ]:
        with pytest.raises(ProviderUnavailableError):
            validate_provider_base_url(bad, provider="test")


@pytest.mark.asyncio
async def test_blockstream_adapter_normalization_and_errors() -> None:
    genesis_hash = "000000000019d6689c085ae165831e934ff763ae46a2a6c172b3f1b60a8ce26f"
    genesis_addr = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
    genesis_tx = "4a5e1e4baab89f3a32518a88c31bc87f618f76673e2cc77ab2127b7afdeda33b"

    def handler(request: httpx.Request) -> httpx.Response:
        path = request.url.path
        if path.endswith("/blocks/tip/height"):
            return httpx.Response(200, text="880000")
        if path.endswith("/blocks/tip/hash"):
            return httpx.Response(200, text=genesis_hash)
        if path.endswith(f"/block/{genesis_hash}"):
            return httpx.Response(
                200,
                json={
                    "id": genesis_hash,
                    "height": 0,
                    "timestamp": 1231006505,
                    "tx_count": 1,
                    "size": 285,
                    "weight": 1140,
                },
            )
        if path.endswith(f"/address/{genesis_addr}"):
            return httpx.Response(
                200,
                json={
                    "address": genesis_addr,
                    "chain_stats": {
                        "funded_txo_sum": 5_000_000_000,
                        "spent_txo_sum": 0,
                        "tx_count": 1,
                    },
                    "mempool_stats": {
                        "funded_txo_sum": 0,
                        "spent_txo_sum": 0,
                        "tx_count": 0,
                    },
                },
            )
        if path.endswith(f"/tx/{genesis_tx}"):
            return httpx.Response(
                200,
                json={
                    "txid": genesis_tx,
                    "fee": 0,
                    "size": 204,
                    "weight": 816,
                    "status": {
                        "confirmed": True,
                        "block_height": 0,
                        "block_hash": genesis_hash,
                        "block_time": 1231006505,
                    },
                    "vin": [{"is_coinbase": True}],
                    "vout": [
                        {
                            "scriptpubkey_address": genesis_addr,
                            "scriptpubkey_type": "p2pk",
                            "value": 5_000_000_000,
                        }
                    ],
                },
            )
        return httpx.Response(404)

    adapter = BlockstreamBitcoinAdapter(
        max_retries=0,
        transport=httpx.MockTransport(handler),
    )

    health = await adapter.check_health()
    assert health.reachable is True
    assert health.provenance_status == ProvenanceStatus.LIVE
    assert health.latest_block_height == 880000

    blk = await adapter.get_latest_block()
    assert blk.metadata.chain_model == ChainModel.BITCOIN_UTXO
    assert blk.block_hash == genesis_hash

    addr = await adapter.get_address_info(genesis_addr)
    assert addr.confirmed_balance_btc == "50"
    assert addr.confirmed_balance_sats == 5_000_000_000

    tx = await adapter.get_transaction(genesis_tx)
    assert tx.confirmed is True
    assert len(tx.inputs) == 1 and tx.inputs[0].is_coinbase is True
    assert len(tx.outputs) == 1 and tx.outputs[0].value_btc == "50"

    with pytest.raises(InvalidBlockchainIdentifierError):
        await adapter.get_address_info("0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed")

    with pytest.raises(ResourceNotFoundError):
        await adapter.get_transaction("0" * 64)


@pytest.mark.asyncio
async def test_blockstream_rate_limit_timeout_and_oversized_response() -> None:
    rl_adapter = BlockstreamBitcoinAdapter(
        max_retries=0,
        transport=httpx.MockTransport(lambda _: httpx.Response(429)),
    )
    with pytest.raises(ProviderRateLimitError):
        await rl_adapter.get_latest_block()

    def timeout_handler(_: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timeout")

    to_adapter = BlockstreamBitcoinAdapter(
        max_retries=0,
        transport=httpx.MockTransport(timeout_handler),
    )
    with pytest.raises(ProviderTimeoutError):
        await to_adapter.get_latest_block()

    big_adapter = BlockstreamBitcoinAdapter(
        max_retries=0,
        max_response_bytes=1024,
        transport=httpx.MockTransport(lambda _: httpx.Response(200, text="a" * 2048)),
    )
    with pytest.raises(ProviderInvalidResponseError):
        await big_adapter.get_latest_block()


@pytest.mark.asyncio
async def test_alchemy_evm_adapter_chain_verification_and_no_secret_leak() -> None:
    secret_key = "SUPER_SECRET_TEST_ALCHEMY_KEY_XYZ"
    eth_addr = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"
    tx_hash = "0x" + "a" * 64

    def rpc_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        method = body["method"]
        if method == "eth_chainId":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": "0x1"})
        if method == "eth_blockNumber":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": "0x14"})
        if method == "eth_getBlockByNumber":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "number": "0x14",
                        "hash": "0x" + "b" * 64,
                        "parentHash": "0x" + "c" * 64,
                        "timestamp": "0x67000000",
                        "transactions": [tx_hash],
                        "gasUsed": "0x5208",
                        "gasLimit": "0x1c9c380",
                    },
                },
            )
        if method == "eth_getBalance":
            return httpx.Response(
                200,
                json={"jsonrpc": "2.0", "id": 1, "result": hex(2 * 10**18)},
            )
        if method == "eth_getTransactionByHash":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "hash": tx_hash,
                        "from": eth_addr,
                        "to": eth_addr,
                        "value": hex(10**18),
                        "nonce": "0x3",
                        "gas": "0x5208",
                        "gasPrice": "0x3b9aca00",
                        "blockNumber": "0x14",
                        "blockHash": "0x" + "b" * 64,
                        "transactionIndex": "0x0",
                    },
                },
            )
        if method == "eth_getTransactionReceipt":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "status": "0x1",
                        "gasUsed": "0x5208",
                        "effectiveGasPrice": "0x3b9aca00",
                    },
                },
            )
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": None})

    adapter = AlchemyEvmAdapter(
        api_key=secret_key,
        max_retries=0,
        transport=httpx.MockTransport(rpc_handler),
    )

    blk = await adapter.get_latest_block(ChainNetwork.ETHEREUM)
    assert blk.block_height == 20 and blk.tx_count == 1
    assert blk.metadata.chain_model == ChainModel.EVM_ACCOUNT

    addr = await adapter.get_address_info(ChainNetwork.ETHEREUM, eth_addr)
    assert addr.balance_native == "2" and addr.chain_id == 1

    tx = await adapter.get_transaction(ChainNetwork.ETHEREUM, tx_hash)
    assert tx.value_native == "1" and tx.receipt_status == "SUCCESS"

    # Cross-chain mismatch MUST raise ProviderInvalidResponseError
    with pytest.raises(ProviderInvalidResponseError, match="Chain ID mismatch"):
        await adapter.get_latest_block(ChainNetwork.POLYGON)

    # Missing key fails cleanly without mocking
    unconf = AlchemyEvmAdapter(api_key=None)
    with pytest.raises(ProviderNotConfiguredError):
        await unconf.get_latest_block(ChainNetwork.ETHEREUM)

    # Ensure API key never appears in error messages
    fail_adapter = AlchemyEvmAdapter(
        api_key=secret_key,
        max_retries=0,
        transport=httpx.MockTransport(lambda _: httpx.Response(401)),
    )
    with pytest.raises(ProviderUnavailableError) as exc_info:
        await fail_adapter.get_latest_block(ChainNetwork.ETHEREUM)
    assert secret_key not in str(exc_info.value)


@pytest.mark.asyncio
async def test_blockchain_api_requires_auth_and_lists_honest_status() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with factory() as sess:
            yield sess
            if sess.in_transaction():
                await sess.commit()

    async with factory() as seed:
        await create_user(
            seed,
            email="bc-viewer@agency.example",
            display_name="BC Viewer",
            password="ViewerStrongPassword!123",
            role=UserRole.VIEWER,
        )
        await seed.commit()

    app = create_app()
    app.dependency_overrides[get_db_session] = override_db
    no_alchemy = get_settings().model_copy(update={"alchemy_api_key": None})

    with (
        patch("services.blockchain.registry.get_settings", return_value=no_alchemy),
        TestClient(app) as client,
    ):
        assert client.get("/api/v1/blockchain/networks").status_code == 401

        login = client.post(
            "/api/v1/auth/login",
            json={"email": "bc-viewer@agency.example", "password": "ViewerStrongPassword!123"},
        )
        assert login.status_code == 200

        nets = client.get("/api/v1/blockchain/networks")
        assert nets.status_code == 200
        by_net = {item["network"]: item for item in nets.json()}
        assert by_net["bitcoin"]["configured"] is True
        assert by_net["ethereum"]["configured"] is False
        assert by_net["ethereum"]["provenance_status"] == "UNAVAILABLE"

        eth_res = client.get("/api/v1/blockchain/ethereum/blocks/latest")
        assert eth_res.status_code == 503

    await engine.dispose()
