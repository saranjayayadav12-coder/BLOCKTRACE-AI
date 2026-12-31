"""Unit tests for Phase 07 Wallet & Transaction Intelligence analytics and adapters."""

import json
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from apps.api.app.core.provenance import ChainModel, ChainNetwork, ProvenanceStatus
from services.blockchain.alchemy_evm import AlchemyEvmAdapter
from services.blockchain.blockstream import BlockstreamBitcoinAdapter
from services.blockchain.errors import ProviderInvalidResponseError
from services.blockchain.models import (
    BitcoinTransaction,
    BitcoinTxInput,
    BitcoinTxOutput,
    EvmAssetTransfer,
    ProviderMetadata,
)
from services.intelligence.analytics import (
    build_activity_timeline,
    compute_basic_indicators,
    compute_counterparties,
    normalize_bitcoin_transactions,
    normalize_evm_transfers,
)


def _meta(network: ChainNetwork, provider: str) -> ProviderMetadata:
    model = ChainModel.BITCOIN_UTXO if network == ChainNetwork.BITCOIN else ChainModel.EVM_ACCOUNT
    return ProviderMetadata(
        provider_name=provider,
        network=network,
        chain_model=model,
        retrieved_at=datetime.now(tz=UTC),
        source_reference="unit-test",
        provenance_status=ProvenanceStatus.LIVE,
        limitations=[],
    )


def test_bitcoin_utxo_normalization_and_counterparties() -> None:
    wallet = "1WalletAddr111111111111111111111111"
    cp_in = "1SenderAddr222222222222222222222222"
    cp_out = "1DestAddr33333333333333333333333333"
    t0 = datetime(2026, 1, 1, 10, 0, tzinfo=UTC)
    t1 = t0 + timedelta(minutes=5)

    txs = [
        BitcoinTransaction(
            metadata=_meta(ChainNetwork.BITCOIN, "blockstream_esplora"),
            txid="a" * 64,
            confirmed=True,
            block_height=800000,
            block_time=t0,
            fee_sats=1000,
            fee_btc="0.00001",
            inputs=[BitcoinTxInput(address=cp_in, value_sats=250_000, value_btc="0.0025")],
            outputs=[
                BitcoinTxOutput(index=0, address=wallet, value_sats=249_000, value_btc="0.00249")
            ],
        ),
        BitcoinTransaction(
            metadata=_meta(ChainNetwork.BITCOIN, "blockstream_esplora"),
            txid="b" * 64,
            confirmed=False,
            block_height=None,
            block_time=None,
            fee_sats=500,
            fee_btc="0.000005",
            inputs=[BitcoinTxInput(address=wallet, value_sats=249_000, value_btc="0.00249")],
            outputs=[
                BitcoinTxOutput(index=0, address=cp_out, value_sats=100_000, value_btc="0.001"),
                BitcoinTxOutput(index=1, address=wallet, value_sats=148_500, value_btc="0.001485"),
            ],
        ),
    ]

    norm = normalize_bitcoin_transactions(wallet, txs)
    assert len(norm) == 2
    assert norm[0].direction == "INCOMING"
    assert norm[0].value_raw == "249000"
    assert norm[0].value_decimal == "0.00249"
    # Outgoing value = input from wallet (249000) - change back to wallet (148500) = 100500
    assert norm[1].direction == "OUTGOING"
    assert norm[1].value_raw == "100500"
    assert norm[1].confirmed is False

    cps = compute_counterparties(ChainNetwork.BITCOIN, norm, "blockstream_esplora")
    assert len(cps) == 2
    assert all(c.identity_status == "UNKNOWN" for c in cps)

    # Timeline places unconfirmed BTC tx first and includes balance snapshot
    tl = build_activity_timeline(
        ChainNetwork.BITCOIN,
        norm,
        [],
        balance_symbol="BTC",
        balance_raw="148500",
        balance_decimal="0.001485",
        balance_retrieved_at=t1,
        provider_name="blockstream_esplora",
    )
    assert tl[0].confirmed is False
    assert any(e.event_type == "BALANCE_OBSERVATION" for e in tl)
    # Deduplication check
    assert len({e.observation_key for e in tl}) == len(tl)


def test_evm_transfer_normalization_exact_math_and_missing_metadata() -> None:
    wallet = "0x1111111111111111111111111111111111111111"
    other = "0x2222222222222222222222222222222222222222"
    t0 = datetime(2026, 2, 1, 12, 0, tzinfo=UTC)

    transfers = [
        EvmAssetTransfer(
            metadata=_meta(ChainNetwork.ETHEREUM, "alchemy_evm_rpc"),
            chain_id=1,
            unique_id="ext-1",
            category="external",
            tx_hash="0x" + "c" * 64,
            from_address=other,
            to_address=wallet,
            asset_symbol="ETH",
            amount_raw="1000000000000000000",
            amount_decimal="1",
            block_number=20000000,
            block_timestamp=t0,
            metadata_verified=True,
        ),
        EvmAssetTransfer(
            metadata=_meta(ChainNetwork.ETHEREUM, "alchemy_evm_rpc"),
            chain_id=1,
            unique_id="erc20-1",
            category="erc20",
            tx_hash="0x" + "d" * 64,
            from_address=wallet,
            to_address=other,
            asset_symbol=None,
            token_contract_address="0x3333333333333333333333333333333333333333",
            token_decimals=None,
            amount_raw="999999999999999999999999999",
            amount_decimal=None,
            block_number=20000001,
            block_timestamp=t0 + timedelta(minutes=2),
            metadata_verified=False,
        ),
    ]

    norm_txs, norm_tokens = normalize_evm_transfers(ChainNetwork.ETHEREUM, wallet, "ETH", transfers)
    assert len(norm_txs) == 1
    assert norm_txs[0].direction == "INCOMING"
    assert norm_txs[0].value_decimal == "1"
    assert len(norm_tokens) == 1
    assert norm_tokens[0].token_symbol is None
    assert norm_tokens[0].metadata_verified is False
    assert norm_tokens[0].amount_raw == "999999999999999999999999999"


def test_explainable_indicators_never_assign_risk_scores() -> None:
    wallet = "0x1111111111111111111111111111111111111111"
    cp = "0x2222222222222222222222222222222222222222"
    base_t = datetime(2026, 3, 1, 0, 0, tzinfo=UTC)

    transfers = [
        # 1 incoming + 1 rapid outgoing within 2 minutes + repeated counterparty + outlier
        EvmAssetTransfer(
            metadata=_meta(ChainNetwork.ETHEREUM, "alchemy_evm_rpc"),
            chain_id=1,
            unique_id=f"u-{i}",
            category="external",
            tx_hash=f"0x{i:064x}",
            from_address=cp if i == 0 else wallet,
            to_address=wallet if i == 0 else cp,
            asset_symbol="ETH",
            amount_raw="10000000000000000000" if i == 4 else "100000000000000000",
            amount_decimal="10" if i == 4 else "0.1",
            block_number=21000000 + i,
            block_timestamp=base_t + timedelta(minutes=i * 2),
            metadata_verified=True,
        )
        for i in range(5)
    ]
    norm_txs, _ = normalize_evm_transfers(ChainNetwork.ETHEREUM, wallet, "ETH", transfers)
    cps = compute_counterparties(ChainNetwork.ETHEREUM, norm_txs, "alchemy_evm_rpc")
    indicators = compute_basic_indicators(
        ChainNetwork.ETHEREUM,
        norm_txs,
        cps,
        data_source="alchemy_evm_rpc",
        history_complete=False,
    )
    types = {ind.indicator_type for ind in indicators}
    assert "REPEATED_COUNTERPARTY" in types
    assert "RAPID_OUTGOING_AFTER_INCOMING" in types
    assert "UNUSUALLY_LARGE_TRANSFER" in types
    for ind in indicators:
        assert ind.provenance_status == ProvenanceStatus.INFERRED
        assert ind.supporting_tx_hashes
        assert any("not proof of fraud" in lim.lower() for lim in ind.limitations)
        assert any("truncated" in lim.lower() for lim in ind.limitations)


@pytest.mark.asyncio
async def test_blockstream_history_and_alchemy_transfers_adapters() -> None:
    def btc_handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/txs"):
            return httpx.Response(
                200,
                json=[
                    {
                        "txid": "e" * 64,
                        "status": {"confirmed": True, "block_height": 1, "block_time": 1231006505},
                        "fee": 0,
                        "vin": [{"is_coinbase": True}],
                        "vout": [
                            {
                                "value": 5000000000,
                                "scriptpubkey_address": "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
                            }
                        ],
                    }
                ],
            )
        return httpx.Response(404)

    btc_adapter = BlockstreamBitcoinAdapter(transport=httpx.MockTransport(btc_handler))
    hist = await btc_adapter.get_address_transactions("1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa")
    assert len(hist.transactions) == 1
    assert hist.truncated is False

    secret = "super-secret-alchemy-key-never-expose"

    def evm_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if body["method"] == "eth_chainId":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": "0x1"})
        if body["method"] == "alchemy_getAssetTransfers":
            return httpx.Response(
                200,
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "result": {
                        "transfers": [
                            {
                                "uniqueId": "t1",
                                "category": "erc20",
                                "hash": "0x" + "f" * 64,
                                "from": "0x1111111111111111111111111111111111111111",
                                "to": "0x2222222222222222222222222222222222222222",
                                "asset": "USDC",
                                "blockNum": "0x1234",
                                "rawContract": {
                                    "value": "0xf4240",
                                    "decimal": "0x6",
                                    "address": "0xa0b86991c6218b36c1d19d4a2e9eb0ce3606eb48",
                                },
                                "metadata": {"blockTimestamp": "2026-01-01T00:00:00.000Z"},
                            }
                        ],
                        "pageKey": "next-page",
                    },
                },
            )
        return httpx.Response(500)

    evm_adapter = AlchemyEvmAdapter(api_key=secret, transport=httpx.MockTransport(evm_handler))
    res = await evm_adapter.get_asset_transfers(
        ChainNetwork.ETHEREUM,
        "0x1111111111111111111111111111111111111111",
    )
    assert res.truncated is True
    assert len(res.transfers) == 1
    assert res.transfers[0].amount_decimal == "1"
    assert res.transfers[0].asset_symbol == "USDC"

    # Malformed response raises typed error without leaking API key
    def bad_handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        if body["method"] == "eth_chainId":
            return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": "0x1"})
        return httpx.Response(200, json={"jsonrpc": "2.0", "id": 1, "result": "not-an-object"})

    bad_adapter = AlchemyEvmAdapter(api_key=secret, transport=httpx.MockTransport(bad_handler))
    with pytest.raises(ProviderInvalidResponseError) as exc_info:
        await bad_adapter.get_asset_transfers(
            ChainNetwork.ETHEREUM,
            "0x1111111111111111111111111111111111111111",
        )
    assert secret not in str(exc_info.value)


def _make_eth_tx(idx: int, ts: datetime | None) -> EvmAssetTransfer:
    return EvmAssetTransfer(
        metadata=_meta(ChainNetwork.ETHEREUM, "alchemy_evm_rpc"),
        chain_id=1,
        unique_id=f"burst-{idx}",
        category="external",
        tx_hash=f"0x{idx:064x}",
        from_address="0x1111111111111111111111111111111111111111",
        to_address="0x2222222222222222222222222222222222222222",
        asset_symbol="ETH",
        amount_raw="100000000000000000",
        amount_decimal="0.1",
        block_number=22000000 + idx,
        block_timestamp=ts,
        metadata_verified=True,
    )


def test_activity_burst_indicator_scenarios() -> None:
    wallet = "0x1111111111111111111111111111111111111111"
    day1 = datetime(2026, 4, 1, 10, 0, tzinfo=UTC)
    day2 = datetime(2026, 4, 2, 10, 0, tzinfo=UTC)
    day3 = datetime(2026, 4, 3, 10, 0, tzinfo=UTC)
    day4 = datetime(2026, 4, 4, 10, 0, tzinfo=UTC)

    # 1. Genuine activity burst: 1 tx/day on days 1-3, then 6 txs within latest 24h (day 4)
    burst_transfers = [
        _make_eth_tx(1, day1),
        _make_eth_tx(2, day2),
        _make_eth_tx(3, day3),
        *[_make_eth_tx(10 + i, day4 + timedelta(minutes=i * 15)) for i in range(6)],
    ]
    norm_burst, _ = normalize_evm_transfers(ChainNetwork.ETHEREUM, wallet, "ETH", burst_transfers)
    cps_burst = compute_counterparties(ChainNetwork.ETHEREUM, norm_burst, "alchemy_evm_rpc")
    inds_1 = compute_basic_indicators(
        ChainNetwork.ETHEREUM,
        norm_burst,
        cps_burst,
        data_source="alchemy_evm_rpc",
        history_complete=True,
    )
    inds_2 = compute_basic_indicators(
        ChainNetwork.ETHEREUM,
        norm_burst,
        cps_burst,
        data_source="alchemy_evm_rpc",
        history_complete=True,
    )
    burst_ind = [i for i in inds_1 if i.indicator_type == "ACTIVITY_BURST"]
    assert len(burst_ind) == 1
    assert burst_ind[0].provenance_status == ProvenanceStatus.INFERRED
    assert burst_ind[0].observations["recent_24h_count"] == 6
    assert len(burst_ind[0].supporting_tx_hashes) == 6
    # Deterministic across repeated runs
    burst_ind_2 = [i for i in inds_2 if i.indicator_type == "ACTIVITY_BURST"]
    assert burst_ind[0].observations == burst_ind_2[0].observations
    assert burst_ind[0].explanation == burst_ind_2[0].explanation

    # 2. Normal steady activity: 2 txs/day across 3 days -> NO burst
    steady_transfers = [
        _make_eth_tx(1, day1),
        _make_eth_tx(2, day1 + timedelta(hours=2)),
        _make_eth_tx(3, day2),
        _make_eth_tx(4, day2 + timedelta(hours=2)),
        _make_eth_tx(5, day3),
        _make_eth_tx(6, day3 + timedelta(hours=2)),
    ]
    norm_steady, _ = normalize_evm_transfers(ChainNetwork.ETHEREUM, wallet, "ETH", steady_transfers)
    cps_steady = compute_counterparties(ChainNetwork.ETHEREUM, norm_steady, "alchemy_evm_rpc")
    inds_steady = compute_basic_indicators(
        ChainNetwork.ETHEREUM,
        norm_steady,
        cps_steady,
        data_source="alchemy_evm_rpc",
        history_complete=True,
    )
    assert all(i.indicator_type != "ACTIVITY_BURST" for i in inds_steady)

    # 3. Insufficient history (single day / < 5 txs) -> NO burst
    single_day = [_make_eth_tx(i, day4 + timedelta(minutes=i)) for i in range(6)]
    norm_single, _ = normalize_evm_transfers(ChainNetwork.ETHEREUM, wallet, "ETH", single_day)
    inds_single = compute_basic_indicators(
        ChainNetwork.ETHEREUM,
        norm_single,
        [],
        data_source="alchemy_evm_rpc",
        history_complete=False,
    )
    assert all(i.indicator_type != "ACTIVITY_BURST" for i in inds_single)

    # 4. Duplicate transactions do NOT inflate burst count
    dup_transfers = [
        _make_eth_tx(1, day1),
        _make_eth_tx(2, day2),
        _make_eth_tx(3, day3),
        _make_eth_tx(99, day4),
        _make_eth_tx(99, day4),
        _make_eth_tx(99, day4),
        _make_eth_tx(99, day4),
    ]
    norm_dup, _ = normalize_evm_transfers(ChainNetwork.ETHEREUM, wallet, "ETH", dup_transfers)
    inds_dup = compute_basic_indicators(
        ChainNetwork.ETHEREUM, norm_dup, [], data_source="alchemy_evm_rpc", history_complete=True
    )
    assert all(i.indicator_type != "ACTIVITY_BURST" for i in inds_dup)

    # 5. Unconfirmed Bitcoin transactions (block_time=None) do NOT trigger false burst
    btc_wallet = "1WalletAddr111111111111111111111111"
    unconfirmed_btc = [
        BitcoinTransaction(
            metadata=_meta(ChainNetwork.BITCOIN, "blockstream_esplora"),
            txid=f"{i:064x}",
            confirmed=False,
            block_height=None,
            block_time=None,
            fee_sats=500,
            fee_btc="0.000005",
            inputs=[BitcoinTxInput(address="1Other", value_sats=10000, value_btc="0.0001")],
            outputs=[
                BitcoinTxOutput(index=0, address=btc_wallet, value_sats=9500, value_btc="0.000095")
            ],
        )
        for i in range(6)
    ]
    norm_btc = normalize_bitcoin_transactions(btc_wallet, unconfirmed_btc)
    inds_btc = compute_basic_indicators(
        ChainNetwork.BITCOIN,
        norm_btc,
        [],
        data_source="blockstream_esplora",
        history_complete=False,
    )
    assert all(i.indicator_type != "ACTIVITY_BURST" for i in inds_btc)
