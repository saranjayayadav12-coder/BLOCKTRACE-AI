"""Live PostgreSQL & blockchain integration tests for Phase 07 Wallet Intelligence.

Run explicitly:
    $env:RUN_LIVE_INTEGRATION="1"
    uv run pytest tests/integration/test_live_intelligence.py -v
"""

import asyncio
import os
import sys
from uuid import uuid4

import pytest
from apps.api.app.core.config import get_settings
from apps.api.app.core.provenance import ChainNetwork, ProvenanceStatus
from apps.api.app.modules.auth.models import UserRole
from apps.api.app.modules.auth.service import create_user
from apps.api.app.modules.intelligence.schemas import LinkInvestigationWalletRequest
from apps.api.app.modules.intelligence.service import (
    link_wallet_to_investigation,
    list_investigation_wallets,
    list_wallet_counterparties,
    list_wallet_timeline,
    list_wallet_transactions,
    sync_wallet_intelligence,
)
from apps.api.app.modules.investigations.audit_verify import verify_investigation_audit_chain
from apps.api.app.modules.investigations.schemas import CreateInvestigationRequest
from apps.api.app.modules.investigations.service import create_investigation
from services.blockchain.registry import BlockchainProviderRegistry
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine

if sys.platform == "win32":
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())

pytestmark = pytest.mark.skipif(
    os.environ.get("RUN_LIVE_INTEGRATION") != "1",
    reason="Set RUN_LIVE_INTEGRATION=1 with live PostgreSQL & blockchain providers.",
)

BTC_GENESIS_ADDR = "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"
ETH_PUBLIC_ADDR = "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045"


@pytest.mark.asyncio
async def test_live_wallet_intelligence_btc_and_evm_persistence() -> None:
    settings = get_settings()
    assert settings.database_url is not None
    registry = BlockchainProviderRegistry(settings)
    engine = create_async_engine(settings.database_url.get_secret_value(), future=True)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    email = f"intel-live-{uuid4().hex[:8]}@blocktrace.local"
    user_id: str | None = None
    inv_id: str | None = None
    created_wallet_ids: list[str] = []

    try:
        async with factory() as sess:
            user = await create_user(
                sess,
                email=email,
                display_name="Intel Live Tester",
                password=f"IntelLive!{uuid4().hex}",
                role=UserRole.ADMIN,
            )
            inv = await create_investigation(
                sess,
                user,
                CreateInvestigationRequest(
                    title="Live Wallet Intelligence Case",
                    description="Isolated Phase 07 live integration test.",
                    category="Fraud",
                ),
            )
            user_id, inv_id = user.id, inv.id

            # 1. Live Bitcoin UTXO profiling & persistence
            btc_wallet = await sync_wallet_intelligence(
                sess, registry, ChainNetwork.BITCOIN, BTC_GENESIS_ADDR, force_refresh=True
            )
            created_wallet_ids.append(btc_wallet.id)
            assert btc_wallet.provenance_status == ProvenanceStatus.LIVE.value
            assert btc_wallet.balance_status == "AVAILABLE"
            assert btc_wallet.balance_raw is not None and int(btc_wallet.balance_raw) > 0

            btc_txs = await list_wallet_transactions(
                sess, registry, ChainNetwork.BITCOIN, BTC_GENESIS_ADDR, limit=10
            )
            assert btc_txs.total >= 1

            btc_tl = await list_wallet_timeline(
                sess, registry, ChainNetwork.BITCOIN, BTC_GENESIS_ADDR, limit=10
            )
            assert btc_tl.total >= 1

            # 2. Link BTC wallet to investigation & verify chained audit event
            link = await link_wallet_to_investigation(
                sess,
                registry,
                user,
                inv.id,
                LinkInvestigationWalletRequest(
                    network=ChainNetwork.BITCOIN,
                    address=BTC_GENESIS_ADDR,
                    role_label="REPORTED_WALLET",
                    notes="Phase 07 live integration test.",
                ),
            )
            assert link.wallet.id == btc_wallet.id
            linked = await list_investigation_wallets(sess, user, inv.id)
            assert len(linked) == 1

            chain_report = await verify_investigation_audit_chain(sess, inv.id)
            assert chain_report.valid is True
            assert chain_report.chained_event_count >= 2  # CREATED + WALLET_LINKED

            # 3. Live EVM profiling & persistence across all 4 EVM networks (when key configured)
            if registry.evm.is_configured:
                for net in (
                    ChainNetwork.ETHEREUM,
                    ChainNetwork.POLYGON,
                    ChainNetwork.BSC,
                    ChainNetwork.ARBITRUM,
                ):
                    evm_wallet = await sync_wallet_intelligence(
                        sess, registry, net, ETH_PUBLIC_ADDR, force_refresh=True
                    )
                    created_wallet_ids.append(evm_wallet.id)
                    assert evm_wallet.provenance_status == ProvenanceStatus.LIVE.value
                    assert evm_wallet.balance_status in ("AVAILABLE", "ZERO")
                    cps = await list_wallet_counterparties(
                        sess, registry, net, ETH_PUBLIC_ADDR, limit=10
                    )
                    assert all(c.identity_status == "UNKNOWN" for c in cps.items)

            await sess.commit()
    finally:
        async with factory() as clean:
            if inv_id:
                await clean.execute(
                    text("DELETE FROM investigation_wallets WHERE investigation_id = :i"),
                    {"i": inv_id},
                )
                await clean.execute(
                    text("DELETE FROM investigation_audit_events WHERE investigation_id = :i"),
                    {"i": inv_id},
                )
                await clean.execute(text("DELETE FROM investigations WHERE id = :i"), {"i": inv_id})
            for wid in created_wallet_ids:
                await clean.execute(text("DELETE FROM wallet_profiles WHERE id = :w"), {"w": wid})
            await clean.execute(
                text("DELETE FROM provider_retrieval_logs WHERE address_normalized IN (:b, :e)"),
                {"b": BTC_GENESIS_ADDR, "e": ETH_PUBLIC_ADDR.lower()},
            )
            await clean.execute(
                text(
                    "DELETE FROM blockchain_transactions WHERE network IN ('bitcoin', 'ethereum') "
                    "AND (from_address IN (:b, :e) OR to_address IN (:b, :e))"
                ),
                {"b": BTC_GENESIS_ADDR, "e": ETH_PUBLIC_ADDR.lower()},
            )
            if user_id:
                await clean.execute(text("DELETE FROM users WHERE id = :u"), {"u": user_id})
            await clean.commit()
        await engine.dispose()
