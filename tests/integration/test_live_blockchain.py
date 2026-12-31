"""Real live blockchain provider integration tests.

Run explicitly:
    $env:RUN_LIVE_INTEGRATION="1"; uv run pytest tests/integration/test_live_blockchain.py -v
"""

import os

import pytest
from apps.api.app.core.config import get_settings
from apps.api.app.core.provenance import ChainModel, ChainNetwork, ProvenanceStatus
from services.blockchain.alchemy_evm import AlchemyEvmAdapter
from services.blockchain.blockstream import BlockstreamBitcoinAdapter

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_INTEGRATION") != "1",
    reason="Set RUN_LIVE_INTEGRATION=1 to execute live external blockchain provider checks.",
)


@pytest.mark.asyncio
async def test_live_blockstream_bitcoin_mainnet() -> None:
    settings = get_settings()
    adapter = BlockstreamBitcoinAdapter(
        base_url=settings.blockstream_api_base_url,
        enabled=settings.blockstream_enabled,
        timeout_seconds=settings.blockchain_request_timeout_seconds,
        max_retries=settings.blockchain_max_retries,
    )

    health = await adapter.check_health()
    assert health.reachable is True, health.detail
    assert health.provenance_status == ProvenanceStatus.LIVE
    assert health.latest_block_height is not None and health.latest_block_height > 800_000

    latest_block = await adapter.get_latest_block()
    assert latest_block.metadata.network == ChainNetwork.BITCOIN
    assert latest_block.metadata.chain_model == ChainModel.BITCOIN_UTXO
    assert latest_block.metadata.provenance_status == ProvenanceStatus.LIVE
    assert len(latest_block.block_hash) == 64

    # Real Bitcoin genesis address & coinbase transaction
    genesis_addr = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
    addr_info = await adapter.get_address_info(genesis_addr)
    assert addr_info.funded_txo_sum_sats >= 5_000_000_000
    assert addr_info.confirmed_balance_sats > 0

    genesis_tx = "4a5e1e4baab89f3a32518a88c31bc87f618f76673e2cc77ab2127b7afdeda33b"
    tx_info = await adapter.get_transaction(genesis_tx)
    assert tx_info.confirmed is True
    assert tx_info.block_height == 0
    assert len(tx_info.outputs) >= 1


@pytest.mark.asyncio
async def test_live_alchemy_evm_if_configured() -> None:
    settings = get_settings()
    if not settings.alchemy_api_key or not settings.alchemy_api_key.get_secret_value().strip():
        pytest.skip("BLOCKED: ALCHEMY_API_KEY is not configured in environment.")

    adapter = AlchemyEvmAdapter(
        api_key=settings.alchemy_api_key.get_secret_value(),
        enabled=settings.alchemy_enabled,
        timeout_seconds=settings.blockchain_request_timeout_seconds,
        max_retries=settings.blockchain_max_retries,
    )
    health = await adapter.check_health(ChainNetwork.ETHEREUM)
    assert health.reachable is True, health.detail
    assert health.provenance_status == ProvenanceStatus.LIVE
    assert health.latest_block_height is not None and health.latest_block_height > 0
