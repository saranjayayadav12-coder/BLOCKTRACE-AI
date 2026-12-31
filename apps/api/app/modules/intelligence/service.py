"""Service layer for Phase 07 Wallet & Transaction Intelligence.

Coordinates:
- Strict Phase 05 network/address validation (rejects invalid identifiers with 400).
- Bounded live provider retrieval via BlockchainProviderRegistry (zero fabrication).
- Redis short-TTL sync freshness cache (optional; degrades gracefully if unavailable).
- Safe PostgreSQL upserts for wallet profiles, transactions, token transfers,
  counterparties, activity timeline observations, indicators & retrieval logs.
- Investigation wallet linking with ownership enforcement and chained audit events.
"""

import time
from datetime import UTC, datetime, timedelta

from apps.api.app.core.provenance import CHAIN_MODELS, ChainModel, ChainNetwork, ProvenanceStatus
from apps.api.app.core.redis import redis_manager
from apps.api.app.modules.auth.models import User
from apps.api.app.modules.intake.lifecycle import IdentifierVerificationStatus
from apps.api.app.modules.intake.models import VictimIntakeSubmission
from apps.api.app.modules.intake.validation import validate_wallet_address
from apps.api.app.modules.intelligence.models import (
    BlockchainTransaction,
    CounterpartyRelationship,
    IntelligenceIndicator,
    InvestigationWallet,
    ProviderRetrievalLog,
    TokenTransfer,
    WalletActivityObservation,
    WalletProfile,
)
from apps.api.app.modules.intelligence.schemas import (
    CounterpartyResponse,
    IndicatorResponse,
    IndicatorsListResponse,
    InvestigationWalletResponse,
    LinkInvestigationWalletRequest,
    NormalizedTransactionResponse,
    PaginatedCounterpartiesResponse,
    PaginatedTimelineResponse,
    PaginatedTransactionsResponse,
    PaginatedTransfersResponse,
    TimelineEntryResponse,
    TokenTransferResponse,
    WalletProfileResponse,
)
from apps.api.app.modules.investigations.lifecycle import InvestigationEventType
from apps.api.app.modules.investigations.models import Investigation
from apps.api.app.modules.investigations.service import (
    InvestigationForbiddenError,
    InvestigationNotFoundError,
    _record_event,
    can_modify_investigation,
    can_view_investigation,
)
from services.blockchain.alchemy_evm import EVM_CHAIN_CONFIG
from services.blockchain.errors import (
    BlockchainProviderError,
    InvalidBlockchainIdentifierError,
)
from services.blockchain.models import EvmAssetTransfer, satoshis_to_btc_str, wei_to_native_str
from services.blockchain.registry import BlockchainProviderRegistry
from services.intelligence.analytics import (
    NormalizedTokenTransfer,
    NormalizedTxRecord,
    build_activity_timeline,
    compute_basic_indicators,
    compute_counterparties,
    normalize_bitcoin_transactions,
    normalize_evm_transfers,
)
from sqlalchemy import delete, func, or_, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.ext.asyncio import AsyncSession

_SYNC_CACHE_TTL_SECONDS = 60


def _native_symbol_for_network(network: ChainNetwork) -> str:
    if network == ChainNetwork.BITCOIN:
        return "BTC"
    return EVM_CHAIN_CONFIG[network][2]


def _validate_and_normalize_address(network: ChainNetwork, address: str) -> tuple[str, str]:
    raw = address.strip()
    normalized, v_status = validate_wallet_address(network, raw)
    if v_status != IdentifierVerificationStatus.FORMAT_VALID or normalized is None:
        raise InvalidBlockchainIdentifierError(f"Invalid {network.value} address format.")
    # Preserve lowercase canonical key for EVM lookups while keeping checksum in original.
    key = normalized if network == ChainNetwork.BITCOIN else normalized.lower()
    return normalized, key


def _wallet_to_response(row: WalletProfile, *, cached: bool = False) -> WalletProfileResponse:
    return WalletProfileResponse(
        id=row.id,
        network=ChainNetwork(row.network),
        chain_model=ChainModel(row.chain_model),
        address_original=row.address_original,
        address_normalized=row.address_normalized,
        validation_status=row.validation_status,
        native_symbol=row.native_symbol,
        balance_raw=row.balance_raw,
        balance_decimal=row.balance_decimal,
        balance_status=row.balance_status,
        tx_count=row.tx_count,
        incoming_tx_count=row.incoming_tx_count,
        outgoing_tx_count=row.outgoing_tx_count,
        total_incoming_raw=row.total_incoming_raw,
        total_incoming_decimal=row.total_incoming_decimal,
        total_outgoing_raw=row.total_outgoing_raw,
        total_outgoing_decimal=row.total_outgoing_decimal,
        first_seen_at=row.first_seen_at,
        last_seen_at=row.last_seen_at,
        history_complete=row.history_complete,
        provider_name=row.provider_name,
        source_reference=row.source_reference,
        provenance_status=ProvenanceStatus(row.provenance_status),
        limitations=list(row.limitations_json or []),
        retrieved_at=row.retrieved_at,
        updated_at=row.updated_at,
        cached=cached,
    )


def _tx_to_response(row: BlockchainTransaction) -> NormalizedTransactionResponse:
    return NormalizedTransactionResponse(
        id=row.id,
        network=ChainNetwork(row.network),
        chain_model=ChainModel(row.chain_model),
        tx_hash=row.tx_hash,
        block_number=row.block_number,
        block_hash=row.block_hash,
        block_timestamp=row.block_timestamp,
        confirmed=row.confirmed,
        confirmation_count=row.confirmation_count,
        from_address=row.from_address,
        to_address=row.to_address,
        native_symbol=row.native_symbol,
        value_raw=row.value_raw,
        value_decimal=row.value_decimal,
        fee_raw=row.fee_raw,
        fee_decimal=row.fee_decimal,
        gas_used=row.gas_used,
        gas_price_raw=row.gas_price_raw,
        nonce=row.nonce,
        receipt_status=row.receipt_status,
        input_data_available=row.input_data_available,
        inputs=list(row.inputs_json or []),
        outputs=list(row.outputs_json or []),
        provider_name=row.provider_name,
        source_reference=row.source_reference,
        provenance_status=ProvenanceStatus(row.provenance_status),
        limitations=list(row.limitations_json or []),
        retrieved_at=row.retrieved_at,
    )


def _transfer_to_response(row: TokenTransfer) -> TokenTransferResponse:
    return TokenTransferResponse(
        id=row.id,
        network=ChainNetwork(row.network),
        tx_hash=row.tx_hash,
        transfer_key=row.transfer_key,
        token_contract_address=row.token_contract_address,
        token_symbol=row.token_symbol,
        token_name=row.token_name,
        token_decimals=row.token_decimals,
        metadata_verified=row.metadata_verified,
        from_address=row.from_address,
        to_address=row.to_address,
        amount_raw=row.amount_raw,
        amount_decimal=row.amount_decimal,
        block_number=row.block_number,
        block_timestamp=row.block_timestamp,
        log_index=row.log_index,
        provider_name=row.provider_name,
        source_reference=row.source_reference,
        provenance_status=ProvenanceStatus(row.provenance_status),
        limitations=list(row.limitations_json or []),
        retrieved_at=row.retrieved_at,
    )


def _counterparty_to_response(row: CounterpartyRelationship) -> CounterpartyResponse:
    return CounterpartyResponse(
        id=row.id,
        network=ChainNetwork(row.network),
        counterparty_address=row.counterparty_address,
        identity_status=row.identity_status,
        tx_count=row.tx_count,
        incoming_count=row.incoming_count,
        outgoing_count=row.outgoing_count,
        total_incoming_raw=row.total_incoming_raw,
        total_incoming_decimal=row.total_incoming_decimal,
        total_outgoing_raw=row.total_outgoing_raw,
        total_outgoing_decimal=row.total_outgoing_decimal,
        first_seen_at=row.first_seen_at,
        last_seen_at=row.last_seen_at,
        related_tx_hashes=list(row.related_tx_hashes_json or []),
        provenance_status=ProvenanceStatus(row.provenance_status),
        provider_name=row.provider_name,
        updated_at=row.updated_at,
    )


def _timeline_to_response(row: WalletActivityObservation) -> TimelineEntryResponse:
    return TimelineEntryResponse(
        id=row.id,
        network=ChainNetwork(row.network),
        observation_key=row.observation_key,
        event_type=row.event_type,
        tx_hash=row.tx_hash,
        counterparty_address=row.counterparty_address,
        direction=row.direction,
        asset_symbol=row.asset_symbol,
        amount_raw=row.amount_raw,
        amount_decimal=row.amount_decimal,
        confirmed=row.confirmed,
        block_number=row.block_number,
        observed_at=row.observed_at,
        provenance_status=ProvenanceStatus(row.provenance_status),
        provider_name=row.provider_name,
        metadata=dict(row.metadata_json or {}),
    )


def _indicator_to_response(row: IntelligenceIndicator) -> IndicatorResponse:
    return IndicatorResponse(
        id=row.id,
        network=ChainNetwork(row.network),
        indicator_type=row.indicator_type,
        window_key=row.window_key,
        explanation=row.explanation,
        supporting_tx_hashes=list(row.supporting_tx_hashes_json or []),
        observations=dict(row.observations_json or {}),
        limitations=list(row.limitations_json or []),
        data_source=row.data_source,
        provenance_status=ProvenanceStatus(row.provenance_status),
        detected_at=row.detected_at,
    )


async def _get_existing_wallet(
    session: AsyncSession,
    network: ChainNetwork,
    addr_key: str,
) -> WalletProfile | None:
    res = await session.execute(
        select(WalletProfile).where(
            WalletProfile.network == network.value,
            WalletProfile.address_normalized == addr_key,
        )
    )
    return res.scalar_one_or_none()


async def _check_sync_cache(network: ChainNetwork, addr_key: str) -> bool:
    try:
        client = redis_manager.client
        key = f"intel:wallet_sync:{network.value}:{addr_key}"
        val = await client.get(key)
        return bool(val)
    except Exception:
        return False


async def _mark_sync_cache(network: ChainNetwork, addr_key: str) -> None:
    try:
        client = redis_manager.client
        key = f"intel:wallet_sync:{network.value}:{addr_key}"
        await client.set(key, "1", ex=_SYNC_CACHE_TTL_SECONDS)
    except Exception:
        return


async def _upsert_transactions(
    session: AsyncSession,
    txs: list[NormalizedTxRecord],
) -> None:
    for tx in txs:
        stmt = pg_insert(BlockchainTransaction).values(
            network=tx.network.value,
            chain_model=tx.chain_model.value,
            tx_hash=tx.tx_hash,
            block_number=tx.block_number,
            block_hash=tx.block_hash,
            block_timestamp=tx.block_timestamp,
            confirmed=tx.confirmed,
            confirmation_count=tx.confirmation_count,
            from_address=tx.from_address,
            to_address=tx.to_address,
            native_symbol=tx.native_symbol,
            value_raw=tx.value_raw,
            value_decimal=tx.value_decimal,
            fee_raw=tx.fee_raw,
            fee_decimal=tx.fee_decimal,
            gas_used=tx.gas_used,
            gas_price_raw=tx.gas_price_raw,
            nonce=tx.nonce,
            receipt_status=tx.receipt_status,
            input_data_available=tx.input_data_available,
            inputs_json=tx.inputs,
            outputs_json=tx.outputs,
            provider_name=tx.provider_name,
            source_reference=tx.source_reference,
            provenance_status=tx.provenance_status.value,
            limitations_json=tx.limitations,
            retrieved_at=tx.retrieved_at,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["network", "tx_hash"],
            set_={
                "block_number": stmt.excluded.block_number,
                "block_hash": stmt.excluded.block_hash,
                "block_timestamp": stmt.excluded.block_timestamp,
                "confirmed": stmt.excluded.confirmed,
                "receipt_status": stmt.excluded.receipt_status,
                "value_raw": stmt.excluded.value_raw,
                "value_decimal": stmt.excluded.value_decimal,
                "fee_raw": stmt.excluded.fee_raw,
                "fee_decimal": stmt.excluded.fee_decimal,
                "inputs_json": stmt.excluded.inputs_json,
                "outputs_json": stmt.excluded.outputs_json,
                "retrieved_at": stmt.excluded.retrieved_at,
                "updated_at": datetime.now(tz=UTC),
            },
        )
        await session.execute(stmt)


async def _upsert_token_transfers(
    session: AsyncSession,
    wallet_id: str,
    transfers: list[NormalizedTokenTransfer],
) -> None:
    for tt in transfers:
        stmt = pg_insert(TokenTransfer).values(
            wallet_profile_id=wallet_id,
            network=tt.network.value,
            tx_hash=tt.tx_hash,
            transfer_key=tt.transfer_key,
            token_contract_address=tt.token_contract_address,
            token_symbol=tt.token_symbol,
            token_name=tt.token_name,
            token_decimals=tt.token_decimals,
            metadata_verified=tt.metadata_verified,
            from_address=tt.from_address,
            to_address=tt.to_address,
            amount_raw=tt.amount_raw,
            amount_decimal=tt.amount_decimal,
            block_number=tt.block_number,
            block_timestamp=tt.block_timestamp,
            log_index=tt.log_index,
            provider_name=tt.provider_name,
            source_reference=tt.source_reference,
            provenance_status=tt.provenance_status.value,
            limitations_json=tt.limitations,
            retrieved_at=tt.retrieved_at,
        )
        stmt = stmt.on_conflict_do_update(
            index_elements=["network", "tx_hash", "transfer_key"],
            set_={
                "token_symbol": stmt.excluded.token_symbol,
                "token_decimals": stmt.excluded.token_decimals,
                "amount_raw": stmt.excluded.amount_raw,
                "amount_decimal": stmt.excluded.amount_decimal,
                "block_timestamp": stmt.excluded.block_timestamp,
                "retrieved_at": stmt.excluded.retrieved_at,
            },
        )
        await session.execute(stmt)


async def sync_wallet_intelligence(
    session: AsyncSession,
    registry: BlockchainProviderRegistry,
    network: ChainNetwork,
    address: str,
    *,
    force_refresh: bool = False,
) -> WalletProfile:
    """Retrieve live blockchain data, normalize, persist, and return the WalletProfile."""
    addr_display, addr_key = _validate_and_normalize_address(network, address)
    # Serialize concurrent syncs for the same (network, address) so upsert & snapshot
    # refresh never race on uq_wallet_profiles_net_addr or derived tables.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
        {"lock_key": f"wallet:{network.value}:{addr_key}"},
    )
    existing = await _get_existing_wallet(session, network, addr_key)

    if not force_refresh and existing is not None:
        fresh_window = datetime.now(tz=UTC) - timedelta(seconds=_SYNC_CACHE_TTL_SECONDS)
        if existing.retrieved_at >= fresh_window or await _check_sync_cache(network, addr_key):
            return existing

    start = time.monotonic()
    now = datetime.now(tz=UTC)
    chain_model = CHAIN_MODELS[network]
    native_symbol = _native_symbol_for_network(network)

    balance_raw: str | None = None
    balance_decimal: str | None = None
    balance_status = "UNAVAILABLE"
    tx_count: int | None = None
    provider_name = (
        registry.bitcoin.provider_name
        if network == ChainNetwork.BITCOIN
        else registry.evm.provider_name
    )
    source_ref = ""
    limitations: list[str] = []
    history_complete = False
    norm_txs: list[NormalizedTxRecord] = []
    norm_tokens: list[NormalizedTokenTransfer] = []

    try:
        if network == ChainNetwork.BITCOIN:
            addr_info = await registry.bitcoin.get_address_info(addr_display)
            balance_raw = str(addr_info.confirmed_balance_sats)
            balance_decimal = addr_info.confirmed_balance_btc
            balance_status = "ZERO" if addr_info.confirmed_balance_sats == 0 else "AVAILABLE"
            tx_count = addr_info.chain_tx_count
            source_ref = addr_info.metadata.source_reference
            limitations.extend(addr_info.metadata.limitations)

            history = await registry.bitcoin.get_address_transactions(addr_display, max_pages=2)
            norm_txs = normalize_bitcoin_transactions(addr_display, history.transactions)
            history_complete = not history.truncated and (
                tx_count is not None and len(history.transactions) >= tx_count
            )
            for lim in history.metadata.limitations:
                if lim not in limitations:
                    limitations.append(lim)
        else:
            addr_evm = await registry.evm.get_address_info(network, addr_display)
            bal_int = int(addr_evm.balance_wei)
            balance_raw = addr_evm.balance_wei
            balance_decimal = addr_evm.balance_native
            balance_status = "ZERO" if bal_int == 0 else "AVAILABLE"
            source_ref = addr_evm.metadata.source_reference
            limitations.extend(addr_evm.metadata.limitations)

            combined: list[EvmAssetTransfer] = []
            truncated = False
            try:
                out_hist = await registry.evm.get_asset_transfers(
                    network, addr_display, direction="from", max_count=25
                )
                in_hist = await registry.evm.get_asset_transfers(
                    network, addr_display, direction="to", max_count=25
                )
                combined.extend(out_hist.transfers)
                combined.extend(in_hist.transfers)
                truncated = out_hist.truncated or in_hist.truncated
                for lim in out_hist.metadata.limitations:
                    if lim not in limitations:
                        limitations.append(lim)
            except BlockchainProviderError as transfer_exc:
                # Preserve real live balance while honestly documenting unavailable history.
                limitations.append(
                    f"Asset transfer history unavailable from provider: {transfer_exc}"
                )
                truncated = True

            norm_txs, norm_tokens = normalize_evm_transfers(
                network, addr_display, native_symbol, combined
            )
            tx_count = len(norm_txs) if not truncated else None
            history_complete = not truncated

        latency_ms = int((time.monotonic() - start) * 1000)
        session.add(
            ProviderRetrievalLog(
                network=network.value,
                address_normalized=addr_key,
                operation="wallet_sync",
                provider_name=provider_name,
                provenance_status=ProvenanceStatus.LIVE.value,
                http_status=200,
                record_count=len(norm_txs) + len(norm_tokens),
                truncated=not history_complete,
                latency_ms=latency_ms,
                retrieved_at=now,
            )
        )
    except BlockchainProviderError as exc:
        latency_ms = int((time.monotonic() - start) * 1000)
        session.add(
            ProviderRetrievalLog(
                network=network.value,
                address_normalized=addr_key,
                operation="wallet_sync",
                provider_name=provider_name,
                provenance_status=ProvenanceStatus.UNAVAILABLE.value,
                record_count=0,
                truncated=True,
                error_detail=str(exc),
                latency_ms=latency_ms,
                retrieved_at=now,
            )
        )
        await session.flush()
        raise

    # Compute exact integer/Decimal summary aggregates over observed transactions
    in_count = 0
    out_count = 0
    in_raw_sum = 0
    out_raw_sum = 0
    has_in_raw = False
    has_out_raw = False
    timestamps: list[datetime] = []

    for tx in norm_txs:
        if tx.direction == "INCOMING":
            in_count += 1
            if tx.value_raw is not None:
                in_raw_sum += int(tx.value_raw)
                has_in_raw = True
        elif tx.direction == "OUTGOING":
            out_count += 1
            if tx.value_raw is not None:
                out_raw_sum += int(tx.value_raw)
                has_out_raw = True
        if tx.block_timestamp is not None:
            ts = tx.block_timestamp
            timestamps.append(ts if ts.tzinfo is not None else ts.replace(tzinfo=UTC))

    def _fmt_sum(raw: int) -> str:
        return (
            satoshis_to_btc_str(raw) if network == ChainNetwork.BITCOIN else wei_to_native_str(raw)
        )

    first_seen = min(timestamps) if timestamps else None
    last_seen = max(timestamps) if timestamps else None

    if existing is None:
        wallet = WalletProfile(
            network=network.value,
            chain_model=chain_model.value,
            address_original=addr_display,
            address_normalized=addr_key,
            validation_status=IdentifierVerificationStatus.FORMAT_VALID.value,
            native_symbol=native_symbol,
            balance_raw=balance_raw,
            balance_decimal=balance_decimal,
            balance_status=balance_status,
            tx_count=tx_count,
            incoming_tx_count=in_count,
            outgoing_tx_count=out_count,
            total_incoming_raw=str(in_raw_sum) if has_in_raw else None,
            total_incoming_decimal=_fmt_sum(in_raw_sum) if has_in_raw else None,
            total_outgoing_raw=str(out_raw_sum) if has_out_raw else None,
            total_outgoing_decimal=_fmt_sum(out_raw_sum) if has_out_raw else None,
            first_seen_at=first_seen,
            last_seen_at=last_seen,
            history_complete=history_complete,
            provider_name=provider_name,
            source_reference=source_ref,
            provenance_status=ProvenanceStatus.LIVE.value,
            limitations_json=limitations,
            retrieved_at=now,
        )
        session.add(wallet)
        await session.flush()
    else:
        wallet = existing
        wallet.address_original = addr_display
        wallet.balance_raw = balance_raw
        wallet.balance_decimal = balance_decimal
        wallet.balance_status = balance_status
        wallet.tx_count = tx_count
        wallet.incoming_tx_count = in_count
        wallet.outgoing_tx_count = out_count
        wallet.total_incoming_raw = str(in_raw_sum) if has_in_raw else None
        wallet.total_incoming_decimal = _fmt_sum(in_raw_sum) if has_in_raw else None
        wallet.total_outgoing_raw = str(out_raw_sum) if has_out_raw else None
        wallet.total_outgoing_decimal = _fmt_sum(out_raw_sum) if has_out_raw else None
        wallet.first_seen_at = first_seen
        wallet.last_seen_at = last_seen
        wallet.history_complete = history_complete
        wallet.provider_name = provider_name
        wallet.source_reference = source_ref
        wallet.provenance_status = ProvenanceStatus.LIVE.value
        wallet.limitations_json = limitations
        wallet.retrieved_at = now
        wallet.updated_at = now
        await session.flush()

    await _upsert_transactions(session, norm_txs)
    await _upsert_token_transfers(session, wallet.id, norm_tokens)

    # Recompute derived counterparty, timeline & indicator snapshots for this wallet
    cps = compute_counterparties(network, norm_txs, provider_name)
    await session.execute(
        delete(CounterpartyRelationship).where(
            CounterpartyRelationship.wallet_profile_id == wallet.id
        )
    )
    for cp in cps:
        session.add(
            CounterpartyRelationship(
                wallet_profile_id=wallet.id,
                network=network.value,
                counterparty_address=cp.counterparty_address,
                identity_status=cp.identity_status,
                tx_count=cp.tx_count,
                incoming_count=cp.incoming_count,
                outgoing_count=cp.outgoing_count,
                total_incoming_raw=cp.total_incoming_raw,
                total_incoming_decimal=cp.total_incoming_decimal,
                total_outgoing_raw=cp.total_outgoing_raw,
                total_outgoing_decimal=cp.total_outgoing_decimal,
                first_seen_at=cp.first_seen_at,
                last_seen_at=cp.last_seen_at,
                related_tx_hashes_json=cp.related_tx_hashes,
                provenance_status=cp.provenance_status.value,
                provider_name=cp.provider_name,
            )
        )

    timeline = build_activity_timeline(
        network,
        norm_txs,
        norm_tokens,
        balance_symbol=native_symbol,
        balance_raw=balance_raw,
        balance_decimal=balance_decimal,
        balance_retrieved_at=now,
        provider_name=provider_name,
    )
    await session.execute(
        delete(WalletActivityObservation).where(
            WalletActivityObservation.wallet_profile_id == wallet.id
        )
    )
    for entry in timeline:
        session.add(
            WalletActivityObservation(
                wallet_profile_id=wallet.id,
                network=network.value,
                observation_key=entry.observation_key,
                event_type=entry.event_type,
                tx_hash=entry.tx_hash,
                counterparty_address=entry.counterparty_address,
                direction=entry.direction,
                asset_symbol=entry.asset_symbol,
                amount_raw=entry.amount_raw,
                amount_decimal=entry.amount_decimal,
                confirmed=entry.confirmed,
                block_number=entry.block_number,
                observed_at=entry.observed_at,
                provenance_status=entry.provenance_status.value,
                provider_name=entry.provider_name,
                metadata_json=entry.metadata,
            )
        )

    indicators = compute_basic_indicators(
        network,
        norm_txs,
        cps,
        data_source=provider_name,
        history_complete=history_complete,
    )
    await session.execute(
        delete(IntelligenceIndicator).where(IntelligenceIndicator.wallet_profile_id == wallet.id)
    )
    for ind in indicators:
        session.add(
            IntelligenceIndicator(
                wallet_profile_id=wallet.id,
                network=network.value,
                indicator_type=ind.indicator_type,
                window_key=ind.window_key,
                explanation=ind.explanation,
                supporting_tx_hashes_json=ind.supporting_tx_hashes,
                observations_json=ind.observations,
                limitations_json=ind.limitations,
                data_source=ind.data_source,
                provenance_status=ind.provenance_status.value,
                detected_at=ind.detected_at,
            )
        )

    await session.flush()
    await _mark_sync_cache(network, addr_key)
    return wallet


async def get_wallet_profile(
    session: AsyncSession,
    registry: BlockchainProviderRegistry,
    network: ChainNetwork,
    address: str,
    *,
    refresh: bool = False,
) -> WalletProfileResponse:
    _, addr_key = _validate_and_normalize_address(network, address)
    existing = await _get_existing_wallet(session, network, addr_key)
    was_fresh = (
        not refresh
        and existing is not None
        and existing.retrieved_at
        >= datetime.now(tz=UTC) - timedelta(seconds=_SYNC_CACHE_TTL_SECONDS)
    )
    wallet = await sync_wallet_intelligence(
        session, registry, network, address, force_refresh=refresh
    )
    return _wallet_to_response(wallet, cached=was_fresh)


async def list_wallet_transactions(
    session: AsyncSession,
    registry: BlockchainProviderRegistry,
    network: ChainNetwork,
    address: str,
    *,
    limit: int = 25,
    offset: int = 0,
) -> PaginatedTransactionsResponse:
    wallet = await sync_wallet_intelligence(session, registry, network, address)
    if network == ChainNetwork.BITCOIN:
        # Filter via persisted wallet activity tx hashes (exact UTXO input/output attribution).
        obs_hashes_res = await session.execute(
            select(WalletActivityObservation.tx_hash).where(
                WalletActivityObservation.wallet_profile_id == wallet.id,
                WalletActivityObservation.tx_hash.is_not(None),
            )
        )
        tx_hashes = [h for h in obs_hashes_res.scalars().all() if h]
        if not tx_hashes:
            return PaginatedTransactionsResponse(
                items=[],
                total=0,
                limit=limit,
                offset=offset,
                history_complete=wallet.history_complete,
                limitations=list(wallet.limitations_json or []),
            )
        base_q = select(BlockchainTransaction).where(
            BlockchainTransaction.network == network.value,
            BlockchainTransaction.tx_hash.in_(tx_hashes),
        )
    else:
        addr_match = wallet.address_normalized
        base_q = select(BlockchainTransaction).where(
            BlockchainTransaction.network == network.value,
            or_(
                func.lower(BlockchainTransaction.from_address) == addr_match,
                func.lower(BlockchainTransaction.to_address) == addr_match,
            ),
        )

    total = int(
        (await session.execute(select(func.count()).select_from(base_q.subquery()))).scalar_one()
    )
    res = await session.execute(
        base_q.order_by(
            BlockchainTransaction.block_timestamp.desc().nulls_first(),
            BlockchainTransaction.block_number.desc().nulls_first(),
        )
        .limit(limit)
        .offset(offset)
    )
    return PaginatedTransactionsResponse(
        items=[_tx_to_response(r) for r in res.scalars().all()],
        total=total,
        limit=limit,
        offset=offset,
        history_complete=wallet.history_complete,
        limitations=list(wallet.limitations_json or []),
    )


async def list_wallet_transfers(
    session: AsyncSession,
    registry: BlockchainProviderRegistry,
    network: ChainNetwork,
    address: str,
    *,
    limit: int = 25,
    offset: int = 0,
) -> PaginatedTransfersResponse:
    if network == ChainNetwork.BITCOIN:
        return PaginatedTransfersResponse(
            items=[],
            total=0,
            limit=limit,
            offset=offset,
            supported=False,
            limitations=["ERC-20 token transfers do not apply to Bitcoin UTXO networks."],
        )
    wallet = await sync_wallet_intelligence(session, registry, network, address)
    base_q = select(TokenTransfer).where(TokenTransfer.wallet_profile_id == wallet.id)
    total = int(
        (await session.execute(select(func.count()).select_from(base_q.subquery()))).scalar_one()
    )
    res = await session.execute(
        base_q.order_by(
            TokenTransfer.block_timestamp.desc().nulls_first(),
            TokenTransfer.block_number.desc().nulls_first(),
        )
        .limit(limit)
        .offset(offset)
    )
    return PaginatedTransfersResponse(
        items=[_transfer_to_response(r) for r in res.scalars().all()],
        total=total,
        limit=limit,
        offset=offset,
        supported=True,
        limitations=list(wallet.limitations_json or []),
    )


async def list_wallet_counterparties(
    session: AsyncSession,
    registry: BlockchainProviderRegistry,
    network: ChainNetwork,
    address: str,
    *,
    limit: int = 25,
    offset: int = 0,
) -> PaginatedCounterpartiesResponse:
    wallet = await sync_wallet_intelligence(session, registry, network, address)
    base_q = select(CounterpartyRelationship).where(
        CounterpartyRelationship.wallet_profile_id == wallet.id
    )
    total = int(
        (await session.execute(select(func.count()).select_from(base_q.subquery()))).scalar_one()
    )
    res = await session.execute(
        base_q.order_by(
            CounterpartyRelationship.tx_count.desc(),
            CounterpartyRelationship.counterparty_address.asc(),
        )
        .limit(limit)
        .offset(offset)
    )
    return PaginatedCounterpartiesResponse(
        items=[_counterparty_to_response(r) for r in res.scalars().all()],
        total=total,
        limit=limit,
        offset=offset,
    )


async def list_wallet_timeline(
    session: AsyncSession,
    registry: BlockchainProviderRegistry,
    network: ChainNetwork,
    address: str,
    *,
    limit: int = 25,
    offset: int = 0,
) -> PaginatedTimelineResponse:
    wallet = await sync_wallet_intelligence(session, registry, network, address)
    base_q = select(WalletActivityObservation).where(
        WalletActivityObservation.wallet_profile_id == wallet.id
    )
    total = int(
        (await session.execute(select(func.count()).select_from(base_q.subquery()))).scalar_one()
    )
    res = await session.execute(
        base_q.order_by(
            WalletActivityObservation.confirmed.asc(),
            WalletActivityObservation.observed_at.desc().nulls_first(),
        )
        .limit(limit)
        .offset(offset)
    )
    return PaginatedTimelineResponse(
        items=[_timeline_to_response(r) for r in res.scalars().all()],
        total=total,
        limit=limit,
        offset=offset,
    )


async def list_wallet_indicators(
    session: AsyncSession,
    registry: BlockchainProviderRegistry,
    network: ChainNetwork,
    address: str,
) -> IndicatorsListResponse:
    wallet = await sync_wallet_intelligence(session, registry, network, address)
    res = await session.execute(
        select(IntelligenceIndicator)
        .where(IntelligenceIndicator.wallet_profile_id == wallet.id)
        .order_by(IntelligenceIndicator.indicator_type.asc())
    )
    items = [_indicator_to_response(r) for r in res.scalars().all()]
    return IndicatorsListResponse(items=items, total=len(items))


async def link_wallet_to_investigation(
    session: AsyncSession,
    registry: BlockchainProviderRegistry,
    user: User,
    investigation_id: str,
    payload: LinkInvestigationWalletRequest,
) -> InvestigationWalletResponse:
    inv = await session.get(Investigation, investigation_id)
    if inv is None:
        raise InvestigationNotFoundError("Investigation not found.")
    if not can_modify_investigation(user, inv):
        raise InvestigationForbiddenError("Insufficient permissions to link a wallet.")

    if payload.intake_id:
        intake = await session.get(VictimIntakeSubmission, payload.intake_id)
        if intake is None or intake.investigation_id != investigation_id:
            raise InvalidBlockchainIdentifierError(
                "Specified intake_id does not belong to this investigation."
            )

    wallet = await sync_wallet_intelligence(session, registry, payload.network, payload.address)
    # Serialize concurrent link operations for the same (investigation_id, wallet_profile_id)
    # so only one link row and exactly one WALLET_LINKED audit event are ever created.
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
        {"lock_key": f"inv_wallet:{investigation_id}:{wallet.id}"},
    )
    existing_link = (
        await session.execute(
            select(InvestigationWallet).where(
                InvestigationWallet.investigation_id == investigation_id,
                InvestigationWallet.wallet_profile_id == wallet.id,
            )
        )
    ).scalar_one_or_none()
    if existing_link is None:
        link = InvestigationWallet(
            investigation_id=investigation_id,
            wallet_profile_id=wallet.id,
            intake_id=payload.intake_id,
            added_by_user_id=user.id,
            role_label=payload.role_label.strip().upper(),
            notes=payload.notes.strip() if payload.notes else None,
        )
        session.add(link)
        await session.flush()
        await _record_event(
            session,
            investigation_id=investigation_id,
            actor_id=user.id,
            event_type=InvestigationEventType.WALLET_LINKED,
            metadata={
                "wallet_profile_id": wallet.id,
                "network": wallet.network,
                "address": wallet.address_original,
                "role_label": link.role_label,
                "intake_id": link.intake_id,
            },
        )
    else:
        link = existing_link

    return InvestigationWalletResponse(
        id=link.id,
        investigation_id=link.investigation_id,
        wallet_profile_id=link.wallet_profile_id,
        intake_id=link.intake_id,
        added_by_user_id=link.added_by_user_id,
        role_label=link.role_label,
        notes=link.notes,
        created_at=link.created_at,
        wallet=_wallet_to_response(wallet),
    )


async def list_investigation_wallets(
    session: AsyncSession,
    user: User,
    investigation_id: str,
) -> list[InvestigationWalletResponse]:
    inv = await session.get(Investigation, investigation_id)
    if inv is None:
        raise InvestigationNotFoundError("Investigation not found.")
    if not can_view_investigation(user, inv):
        raise InvestigationForbiddenError("Insufficient permissions to view this investigation.")

    rows = (
        await session.execute(
            select(InvestigationWallet, WalletProfile)
            .join(WalletProfile, WalletProfile.id == InvestigationWallet.wallet_profile_id)
            .where(InvestigationWallet.investigation_id == investigation_id)
            .order_by(InvestigationWallet.created_at.desc())
        )
    ).all()
    return [
        InvestigationWalletResponse(
            id=link.id,
            investigation_id=link.investigation_id,
            wallet_profile_id=link.wallet_profile_id,
            intake_id=link.intake_id,
            added_by_user_id=link.added_by_user_id,
            role_label=link.role_label,
            notes=link.notes,
            created_at=link.created_at,
            wallet=_wallet_to_response(wallet),
        )
        for link, wallet in rows
    ]
