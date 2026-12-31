"""Pure, deterministic normalization, counterparty, timeline & indicator analytics.

Strict rules:
- Exact integer / Decimal arithmetic ONLY (zero binary floating-point math).
- Counterparty identity ALWAYS remains "UNKNOWN" in Phase 07 (attribution = Phase 10).
- Basic indicators are transparent observations (ProvenanceStatus.INFERRED),
  NEVER arbitrary risk scores or fraud verdicts.
- Never fabricates missing historical balance snapshots or token metadata.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from decimal import Decimal, InvalidOperation
from statistics import median
from typing import Any

from apps.api.app.core.provenance import ChainModel, ChainNetwork, ProvenanceStatus

from services.blockchain.models import (
    BitcoinTransaction,
    EvmAssetTransfer,
    satoshis_to_btc_str,
    wei_to_native_str,
)

INDICATOR_DISCLAIMER = (
    "Indicator reflects observed on-chain patterns only; it is not proof of fraud, "
    "illicit activity, or wallet ownership."
)


@dataclass(frozen=True)
class NormalizedTxRecord:
    network: ChainNetwork
    chain_model: ChainModel
    tx_hash: str
    block_number: int | None
    block_hash: str | None
    block_timestamp: datetime | None
    confirmed: bool
    confirmation_count: int | None
    from_address: str | None
    to_address: str | None
    direction: str  # INCOMING | OUTGOING | SELF | UNKNOWN
    native_symbol: str
    value_raw: str | None
    value_decimal: str | None
    fee_raw: str | None
    fee_decimal: str | None
    gas_used: int | None
    gas_price_raw: str | None
    nonce: int | None
    receipt_status: str
    input_data_available: bool | None
    inputs: list[dict[str, Any]]
    outputs: list[dict[str, Any]]
    provider_name: str
    source_reference: str
    provenance_status: ProvenanceStatus
    limitations: list[str]
    retrieved_at: datetime
    counterparties: list[tuple[str, str, int | None]] = field(default_factory=list)
    # (counterparty_address, direction, value_raw_int_or_None)


@dataclass(frozen=True)
class NormalizedTokenTransfer:
    network: ChainNetwork
    tx_hash: str
    transfer_key: str
    token_contract_address: str | None
    token_symbol: str | None
    token_name: str | None
    token_decimals: int | None
    metadata_verified: bool
    from_address: str | None
    to_address: str | None
    direction: str  # INCOMING | OUTGOING | SELF | UNKNOWN
    amount_raw: str | None
    amount_decimal: str | None
    block_number: int | None
    block_timestamp: datetime | None
    log_index: int | None
    provider_name: str
    source_reference: str
    provenance_status: ProvenanceStatus
    limitations: list[str]
    retrieved_at: datetime


@dataclass(frozen=True)
class CounterpartySummary:
    network: ChainNetwork
    counterparty_address: str
    identity_status: str
    tx_count: int
    incoming_count: int
    outgoing_count: int
    total_incoming_raw: str | None
    total_incoming_decimal: str | None
    total_outgoing_raw: str | None
    total_outgoing_decimal: str | None
    first_seen_at: datetime | None
    last_seen_at: datetime | None
    related_tx_hashes: list[str]
    provenance_status: ProvenanceStatus
    provider_name: str


@dataclass(frozen=True)
class TimelineEntry:
    observation_key: str
    network: ChainNetwork
    event_type: str
    tx_hash: str | None
    counterparty_address: str | None
    direction: str
    asset_symbol: str | None
    amount_raw: str | None
    amount_decimal: str | None
    confirmed: bool
    block_number: int | None
    observed_at: datetime | None
    provenance_status: ProvenanceStatus
    provider_name: str
    metadata: dict[str, Any]


@dataclass(frozen=True)
class IndicatorObservation:
    network: ChainNetwork
    indicator_type: str
    window_key: str
    explanation: str
    supporting_tx_hashes: list[str]
    observations: dict[str, Any]
    limitations: list[str]
    data_source: str
    provenance_status: ProvenanceStatus
    detected_at: datetime


def _format_raw_to_native(network: ChainNetwork, raw: int) -> str:
    if network == ChainNetwork.BITCOIN:
        return satoshis_to_btc_str(raw)
    return wei_to_native_str(raw)


def _norm_addr(network: ChainNetwork, addr: str | None) -> str | None:
    if not addr:
        return None
    return addr if network == ChainNetwork.BITCOIN else addr.lower()


def _direction_for_pair(
    wallet_norm: str,
    from_addr: str | None,
    to_addr: str | None,
    network: ChainNetwork,
) -> str:
    f_n = _norm_addr(network, from_addr)
    t_n = _norm_addr(network, to_addr)
    if f_n == wallet_norm and t_n == wallet_norm:
        return "SELF"
    if f_n == wallet_norm:
        return "OUTGOING"
    if t_n == wallet_norm:
        return "INCOMING"
    return "UNKNOWN"


def normalize_bitcoin_transactions(
    wallet_address: str,
    txs: list[BitcoinTransaction],
) -> list[NormalizedTxRecord]:
    """Normalize Bitcoin UTXO transactions relative to the investigated address."""
    records: list[NormalizedTxRecord] = []
    for tx in txs:
        in_wallet_sats = 0
        out_wallet_sats = 0
        in_other_addrs: dict[str, int] = defaultdict(int)
        out_other_addrs: dict[str, int] = defaultdict(int)

        for vin in tx.inputs:
            if vin.address == wallet_address and vin.value_sats is not None:
                in_wallet_sats += vin.value_sats
            elif vin.address and vin.address != wallet_address:
                in_other_addrs[vin.address] += vin.value_sats or 0

        for vout in tx.outputs:
            if vout.address == wallet_address:
                out_wallet_sats += vout.value_sats
            elif vout.address and vout.address != wallet_address:
                out_other_addrs[vout.address] += vout.value_sats

        if in_wallet_sats > 0 and out_wallet_sats > 0 and not out_other_addrs:
            direction = "SELF"
            value_sats = out_wallet_sats
        elif in_wallet_sats > 0:
            direction = "OUTGOING"
            value_sats = max(0, in_wallet_sats - out_wallet_sats)
        elif out_wallet_sats > 0:
            direction = "INCOMING"
            value_sats = out_wallet_sats
        else:
            direction = "UNKNOWN"
            value_sats = 0

        counterparties: list[tuple[str, str, int | None]] = []
        if direction == "OUTGOING":
            for cp_addr, val in out_other_addrs.items():
                counterparties.append((cp_addr, "OUTGOING", val))
        elif direction == "INCOMING":
            for cp_addr, val in in_other_addrs.items():
                counterparties.append((cp_addr, "INCOMING", val if val > 0 else None))

        from_addr = (
            wallet_address
            if direction in ("OUTGOING", "SELF")
            else next(iter(in_other_addrs), None)
        )
        to_addr = (
            wallet_address
            if direction in ("INCOMING", "SELF")
            else next(iter(out_other_addrs), None)
        )

        records.append(
            NormalizedTxRecord(
                network=ChainNetwork.BITCOIN,
                chain_model=ChainModel.BITCOIN_UTXO,
                tx_hash=tx.txid,
                block_number=tx.block_height,
                block_hash=tx.block_hash,
                block_timestamp=tx.block_time,
                confirmed=tx.confirmed,
                confirmation_count=None,
                from_address=from_addr,
                to_address=to_addr,
                direction=direction,
                native_symbol="BTC",
                value_raw=str(value_sats),
                value_decimal=satoshis_to_btc_str(value_sats),
                fee_raw=str(tx.fee_sats) if tx.fee_sats is not None else None,
                fee_decimal=tx.fee_btc,
                gas_used=None,
                gas_price_raw=None,
                nonce=None,
                receipt_status="CONFIRMED" if tx.confirmed else "UNCONFIRMED",
                input_data_available=None,
                inputs=[inp.model_dump(mode="json") for inp in tx.inputs],
                outputs=[out.model_dump(mode="json") for out in tx.outputs],
                provider_name=tx.metadata.provider_name,
                source_reference=tx.metadata.source_reference,
                provenance_status=tx.metadata.provenance_status,
                limitations=list(tx.metadata.limitations),
                retrieved_at=tx.metadata.retrieved_at,
                counterparties=counterparties,
            )
        )
    return records


def normalize_evm_transfers(
    network: ChainNetwork,
    wallet_address: str,
    native_symbol: str,
    transfers: list[EvmAssetTransfer],
) -> tuple[list[NormalizedTxRecord], list[NormalizedTokenTransfer]]:
    """Split Alchemy asset transfers into normalized native txs and ERC-20 transfers."""
    wallet_norm = wallet_address.lower()
    tx_by_hash: dict[str, NormalizedTxRecord] = {}
    token_transfers: list[NormalizedTokenTransfer] = []
    seen_token_keys: set[tuple[str, str]] = set()

    for tr in transfers:
        direction = _direction_for_pair(wallet_norm, tr.from_address, tr.to_address, network)
        if tr.category == "erc20":
            key = (tr.tx_hash.lower(), tr.unique_id)
            if key in seen_token_keys:
                continue
            seen_token_keys.add(key)
            token_transfers.append(
                NormalizedTokenTransfer(
                    network=network,
                    tx_hash=tr.tx_hash,
                    transfer_key=tr.unique_id,
                    token_contract_address=tr.token_contract_address,
                    token_symbol=tr.asset_symbol,
                    token_name=None,
                    token_decimals=tr.token_decimals,
                    metadata_verified=tr.metadata_verified,
                    from_address=tr.from_address,
                    to_address=tr.to_address,
                    direction=direction,
                    amount_raw=tr.amount_raw,
                    amount_decimal=tr.amount_decimal,
                    block_number=tr.block_number,
                    block_timestamp=tr.block_timestamp,
                    log_index=None,
                    provider_name=tr.metadata.provider_name,
                    source_reference=tr.metadata.source_reference,
                    provenance_status=tr.metadata.provenance_status,
                    limitations=list(tr.metadata.limitations),
                    retrieved_at=tr.metadata.retrieved_at,
                )
            )
            continue

        tx_key = tr.tx_hash.lower()
        if tx_key in tx_by_hash:
            continue
        raw_int: int | None = None
        if tr.amount_raw is not None:
            try:
                raw_int = int(tr.amount_raw)
            except ValueError:
                raw_int = None

        counterparties: list[tuple[str, str, int | None]] = []
        if direction == "OUTGOING" and tr.to_address:
            counterparties.append((tr.to_address, "OUTGOING", raw_int))
        elif direction == "INCOMING" and tr.from_address:
            counterparties.append((tr.from_address, "INCOMING", raw_int))

        tx_by_hash[tx_key] = NormalizedTxRecord(
            network=network,
            chain_model=ChainModel.EVM_ACCOUNT,
            tx_hash=tr.tx_hash,
            block_number=tr.block_number,
            block_hash=None,
            block_timestamp=tr.block_timestamp,
            confirmed=tr.block_number is not None,
            confirmation_count=None,
            from_address=tr.from_address,
            to_address=tr.to_address,
            direction=direction,
            native_symbol=native_symbol,
            value_raw=tr.amount_raw,
            value_decimal=wei_to_native_str(raw_int) if raw_int is not None else tr.amount_decimal,
            fee_raw=None,
            fee_decimal=None,
            gas_used=None,
            gas_price_raw=None,
            nonce=None,
            receipt_status="SUCCESS" if tr.block_number is not None else "PENDING",
            input_data_available=None,
            inputs=[],
            outputs=[],
            provider_name=tr.metadata.provider_name,
            source_reference=tr.metadata.source_reference,
            provenance_status=tr.metadata.provenance_status,
            limitations=list(tr.metadata.limitations),
            retrieved_at=tr.metadata.retrieved_at,
            counterparties=counterparties,
        )

    return list(tx_by_hash.values()), token_transfers


def compute_counterparties(
    network: ChainNetwork,
    transactions: list[NormalizedTxRecord],
    provider_name: str,
) -> list[CounterpartySummary]:
    """Aggregate observed direct counterparties. Identity ALWAYS stays UNKNOWN in Phase 07."""
    stats: dict[str, dict[str, Any]] = {}
    for tx in transactions:
        for cp_addr, direction, val_raw in tx.counterparties:
            norm_key = cp_addr if network == ChainNetwork.BITCOIN else cp_addr.lower()
            entry = stats.setdefault(
                norm_key,
                {
                    "address": cp_addr,
                    "tx_hashes": set(),
                    "in_count": 0,
                    "out_count": 0,
                    "in_raw": 0,
                    "in_has_raw": False,
                    "out_raw": 0,
                    "out_has_raw": False,
                    "first_seen": None,
                    "last_seen": None,
                },
            )
            entry["tx_hashes"].add(tx.tx_hash)
            if direction == "INCOMING":
                entry["in_count"] += 1
                if val_raw is not None:
                    entry["in_raw"] += val_raw
                    entry["in_has_raw"] = True
            elif direction == "OUTGOING":
                entry["out_count"] += 1
                if val_raw is not None:
                    entry["out_raw"] += val_raw
                    entry["out_has_raw"] = True
            if tx.block_timestamp is not None:
                ts = tx.block_timestamp
                if ts.tzinfo is None:
                    ts = ts.replace(tzinfo=UTC)
                if entry["first_seen"] is None or ts < entry["first_seen"]:
                    entry["first_seen"] = ts
                if entry["last_seen"] is None or ts > entry["last_seen"]:
                    entry["last_seen"] = ts

    summaries: list[CounterpartySummary] = []
    for entry in stats.values():
        in_raw = entry["in_raw"] if entry["in_has_raw"] else None
        out_raw = entry["out_raw"] if entry["out_has_raw"] else None
        summaries.append(
            CounterpartySummary(
                network=network,
                counterparty_address=entry["address"],
                identity_status="UNKNOWN",
                tx_count=len(entry["tx_hashes"]),
                incoming_count=entry["in_count"],
                outgoing_count=entry["out_count"],
                total_incoming_raw=str(in_raw) if in_raw is not None else None,
                total_incoming_decimal=(
                    _format_raw_to_native(network, in_raw) if in_raw is not None else None
                ),
                total_outgoing_raw=str(out_raw) if out_raw is not None else None,
                total_outgoing_decimal=(
                    _format_raw_to_native(network, out_raw) if out_raw is not None else None
                ),
                first_seen_at=entry["first_seen"],
                last_seen_at=entry["last_seen"],
                related_tx_hashes=sorted(entry["tx_hashes"]),
                provenance_status=ProvenanceStatus.LIVE,
                provider_name=provider_name,
            )
        )
    summaries.sort(key=lambda c: (-c.tx_count, c.counterparty_address))
    return summaries


def build_activity_timeline(
    network: ChainNetwork,
    transactions: list[NormalizedTxRecord],
    token_transfers: list[NormalizedTokenTransfer],
    *,
    balance_symbol: str | None = None,
    balance_raw: str | None = None,
    balance_decimal: str | None = None,
    balance_retrieved_at: datetime | None = None,
    provider_name: str = "",
) -> list[TimelineEntry]:
    """Build a deduplicated, UTC-ordered timeline (unconfirmed items placed first)."""
    entries: dict[str, TimelineEntry] = {}

    for tx in transactions:
        cp_addr = tx.counterparties[0][0] if tx.counterparties else None
        obs_key = f"tx:{network.value}:{tx.tx_hash.lower()}"
        event_type = (
            "NATIVE_INCOMING"
            if tx.direction == "INCOMING"
            else "NATIVE_OUTGOING"
            if tx.direction == "OUTGOING"
            else "NATIVE_SELF"
            if tx.direction == "SELF"
            else "TRANSACTION"
        )
        entries[obs_key] = TimelineEntry(
            observation_key=obs_key,
            network=network,
            event_type=event_type,
            tx_hash=tx.tx_hash,
            counterparty_address=cp_addr,
            direction=tx.direction,
            asset_symbol=tx.native_symbol,
            amount_raw=tx.value_raw,
            amount_decimal=tx.value_decimal,
            confirmed=tx.confirmed,
            block_number=tx.block_number,
            observed_at=tx.block_timestamp,
            provenance_status=tx.provenance_status,
            provider_name=tx.provider_name,
            metadata={"receipt_status": tx.receipt_status},
        )

    for tt in token_transfers:
        obs_key = f"erc20:{network.value}:{tt.tx_hash.lower()}:{tt.transfer_key}"
        cp_addr = tt.from_address if tt.direction == "INCOMING" else tt.to_address
        entries[obs_key] = TimelineEntry(
            observation_key=obs_key,
            network=network,
            event_type="TOKEN_TRANSFER",
            tx_hash=tt.tx_hash,
            counterparty_address=cp_addr,
            direction=tt.direction,
            asset_symbol=tt.token_symbol or tt.token_contract_address,
            amount_raw=tt.amount_raw,
            amount_decimal=tt.amount_decimal,
            confirmed=tt.block_number is not None,
            block_number=tt.block_number,
            observed_at=tt.block_timestamp,
            provenance_status=tt.provenance_status,
            provider_name=tt.provider_name,
            metadata={
                "token_contract_address": tt.token_contract_address,
                "metadata_verified": tt.metadata_verified,
            },
        )

    if balance_retrieved_at is not None and balance_raw is not None:
        obs_key = f"balance:{network.value}:latest"
        entries[obs_key] = TimelineEntry(
            observation_key=obs_key,
            network=network,
            event_type="BALANCE_OBSERVATION",
            tx_hash=None,
            counterparty_address=None,
            direction="SNAPSHOT",
            asset_symbol=balance_symbol,
            amount_raw=balance_raw,
            amount_decimal=balance_decimal,
            confirmed=True,
            block_number=None,
            observed_at=balance_retrieved_at,
            provenance_status=ProvenanceStatus.LIVE,
            provider_name=provider_name,
            metadata={"snapshot_type": "current_balance_only"},
        )

    def sort_key(item: TimelineEntry) -> tuple[int, float, str]:
        if not item.confirmed or item.observed_at is None:
            return (0, 0.0, item.observation_key)
        ts = item.observed_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        return (1, -ts.timestamp(), item.observation_key)

    return sorted(entries.values(), key=sort_key)


def compute_basic_indicators(
    network: ChainNetwork,
    transactions: list[NormalizedTxRecord],
    counterparties: list[CounterpartySummary],
    *,
    data_source: str,
    history_complete: bool,
) -> list[IndicatorObservation]:
    """Derive explainable, non-scoring basic indicators strictly from observed txs."""
    now = datetime.now(tz=UTC)
    base_limits = [INDICATOR_DISCLAIMER]
    if not history_complete:
        base_limits.append(
            "Observed history is truncated/incomplete; indicator reflects the fetched subset only."
        )

    indicators: list[IndicatorObservation] = []
    timed = sorted(
        [t for t in transactions if t.block_timestamp is not None],
        key=lambda t: (
            t.block_timestamp
            if t.block_timestamp is not None and t.block_timestamp.tzinfo is not None
            else (t.block_timestamp.replace(tzinfo=UTC) if t.block_timestamp else now)
        ),
    )

    # 1. High transaction frequency (>= 10 txs within any 1-hour window)
    if len(timed) >= 10:
        for i in range(len(timed)):
            t_start = timed[i].block_timestamp
            assert t_start is not None
            if t_start.tzinfo is None:
                t_start = t_start.replace(tzinfo=UTC)
            window = [
                t
                for t in timed[i:]
                if t.block_timestamp is not None
                and (
                    (
                        t.block_timestamp
                        if t.block_timestamp.tzinfo is not None
                        else t.block_timestamp.replace(tzinfo=UTC)
                    )
                    - t_start
                )
                <= timedelta(hours=1)
            ]
            if len(window) >= 10:
                indicators.append(
                    IndicatorObservation(
                        network=network,
                        indicator_type="HIGH_TX_FREQUENCY",
                        window_key="1h_rolling",
                        explanation=(
                            f"Observed {len(window)} transactions within a 1-hour window "
                            f"starting {t_start.isoformat()}."
                        ),
                        supporting_tx_hashes=[w.tx_hash for w in window[:20]],
                        observations={
                            "count_in_1h": len(window),
                            "window_start": t_start.isoformat(),
                        },
                        limitations=list(base_limits),
                        data_source=data_source,
                        provenance_status=ProvenanceStatus.INFERRED,
                        detected_at=now,
                    )
                )
                break

    # 2. Repeated counterparty interactions (>= 3 txs)
    repeated = [cp for cp in counterparties if cp.tx_count >= 3]
    if repeated:
        top = repeated[0]
        indicators.append(
            IndicatorObservation(
                network=network,
                indicator_type="REPEATED_COUNTERPARTY",
                window_key="observed",
                explanation=(
                    f"Observed {top.tx_count} transactions with counterparty "
                    f"{top.counterparty_address} (identity UNKNOWN)."
                ),
                supporting_tx_hashes=top.related_tx_hashes[:20],
                observations={
                    "counterparty_address": top.counterparty_address,
                    "tx_count": top.tx_count,
                    "total_repeated_counterparties": len(repeated),
                },
                limitations=list(base_limits),
                data_source=data_source,
                provenance_status=ProvenanceStatus.INFERRED,
                detected_at=now,
            )
        )

    # 3. Rapid outgoing transfer following incoming funds (<= 15 minutes)
    rapid_pairs: list[tuple[str, str, int]] = []
    for i, tx_in in enumerate(timed):
        if tx_in.direction != "INCOMING" or tx_in.block_timestamp is None:
            continue
        t_in = tx_in.block_timestamp
        if t_in.tzinfo is None:
            t_in = t_in.replace(tzinfo=UTC)
        for tx_out in timed[i + 1 :]:
            if tx_out.direction != "OUTGOING" or tx_out.block_timestamp is None:
                continue
            t_out = tx_out.block_timestamp
            if t_out.tzinfo is None:
                t_out = t_out.replace(tzinfo=UTC)
            delta_s = int((t_out - t_in).total_seconds())
            if delta_s > 900:
                break
            if delta_s >= 0:
                rapid_pairs.append((tx_in.tx_hash, tx_out.tx_hash, delta_s))
                break
    if rapid_pairs:
        first_in, first_out, secs = rapid_pairs[0]
        indicators.append(
            IndicatorObservation(
                network=network,
                indicator_type="RAPID_OUTGOING_AFTER_INCOMING",
                window_key="15m",
                explanation=(
                    f"Observed {len(rapid_pairs)} instance(s) of an outgoing transaction occurring "
                    f"within 15 minutes of an incoming transaction "
                    f"(shortest observed gap: {secs}s)."
                ),
                supporting_tx_hashes=list({h for pair in rapid_pairs[:10] for h in pair[:2]}),
                observations={
                    "pair_count": len(rapid_pairs),
                    "example_incoming_tx": first_in,
                    "example_outgoing_tx": first_out,
                    "gap_seconds": secs,
                },
                limitations=list(base_limits),
                data_source=data_source,
                provenance_status=ProvenanceStatus.INFERRED,
                detected_at=now,
            )
        )

    # 4. Unusually large transfer relative to observed median (>= 5x median across >= 4 non-zero)
    nonzero_values: list[tuple[Decimal, str]] = []
    for tx in transactions:
        if tx.value_raw:
            try:
                v = Decimal(tx.value_raw)
                if v > 0:
                    nonzero_values.append((v, tx.tx_hash))
            except (InvalidOperation, ValueError):
                continue
    if len(nonzero_values) >= 4:
        med = median(v for v, _ in nonzero_values)
        threshold = med * Decimal(5)
        outliers = [(v, h) for v, h in nonzero_values if v >= threshold]
        if outliers:
            largest_val, largest_hash = max(outliers, key=lambda x: x[0])
            indicators.append(
                IndicatorObservation(
                    network=network,
                    indicator_type="UNUSUALLY_LARGE_TRANSFER",
                    window_key="observed_median_5x",
                    explanation=(
                        f"Observed {len(outliers)} transfer(s) at least 5x the observed median "
                        f"value across {len(nonzero_values)} non-zero transactions."
                    ),
                    supporting_tx_hashes=[h for _, h in outliers[:10]],
                    observations={
                        "outlier_count": len(outliers),
                        "observed_median_raw": str(int(med)),
                        "largest_raw": str(int(largest_val)),
                        "largest_tx_hash": largest_hash,
                    },
                    limitations=list(base_limits),
                    data_source=data_source,
                    provenance_status=ProvenanceStatus.INFERRED,
                    detected_at=now,
                )
            )

    # 5. Repeated failed/reverted transactions (>= 2)
    failed = [t for t in transactions if t.receipt_status == "REVERTED"]
    if len(failed) >= 2:
        indicators.append(
            IndicatorObservation(
                network=network,
                indicator_type="REPEATED_FAILED_TXS",
                window_key="observed",
                explanation=f"Observed {len(failed)} reverted transactions in the fetched set.",
                supporting_tx_hashes=[t.tx_hash for t in failed[:20]],
                observations={"reverted_count": len(failed)},
                limitations=list(base_limits),
                data_source=data_source,
                provenance_status=ProvenanceStatus.INFERRED,
                detected_at=now,
            )
        )

    # 6. Fund fragmentation (BTC tx with >= 5 distinct outputs, or >= 5 distinct outgoing cp in 1h)
    btc_frag = [
        t
        for t in transactions
        if t.chain_model == ChainModel.BITCOIN_UTXO
        and t.direction == "OUTGOING"
        and len({o.get("address") for o in t.outputs if o.get("address")}) >= 5
    ]
    if btc_frag:
        indicators.append(
            IndicatorObservation(
                network=network,
                indicator_type="FUND_FRAGMENTATION",
                window_key="utxo_multi_output",
                explanation=(
                    f"Observed {len(btc_frag)} outgoing Bitcoin transaction(s) distributing "
                    "funds across 5 or more distinct output addresses."
                ),
                supporting_tx_hashes=[t.tx_hash for t in btc_frag[:10]],
                observations={"multi_output_tx_count": len(btc_frag)},
                limitations=list(base_limits),
                data_source=data_source,
                provenance_status=ProvenanceStatus.INFERRED,
                detected_at=now,
            )
        )
    else:
        outgoing_timed = [t for t in timed if t.direction == "OUTGOING" and t.counterparties]
        if len(outgoing_timed) >= 5:
            for i in range(len(outgoing_timed)):
                t_start = outgoing_timed[i].block_timestamp
                assert t_start is not None
                if t_start.tzinfo is None:
                    t_start = t_start.replace(tzinfo=UTC)
                win_cps: set[str] = set()
                win_hashes: list[str] = []
                for t in outgoing_timed[i:]:
                    if t.block_timestamp is None:
                        continue
                    ts = t.block_timestamp
                    if ts.tzinfo is None:
                        ts = ts.replace(tzinfo=UTC)
                    if ts - t_start > timedelta(hours=1):
                        break
                    for cp_addr, _, _ in t.counterparties:
                        win_cps.add(cp_addr.lower() if network != ChainNetwork.BITCOIN else cp_addr)
                    win_hashes.append(t.tx_hash)
                if len(win_cps) >= 5:
                    indicators.append(
                        IndicatorObservation(
                            network=network,
                            indicator_type="FUND_FRAGMENTATION",
                            window_key="1h_outgoing_fanout",
                            explanation=(
                                f"Observed outgoing transfers to {len(win_cps)} distinct "
                                f"addresses within 1 hour starting {t_start.isoformat()}."
                            ),
                            supporting_tx_hashes=win_hashes[:20],
                            observations={"distinct_recipients": len(win_cps)},
                            limitations=list(base_limits),
                            data_source=data_source,
                            provenance_status=ProvenanceStatus.INFERRED,
                            detected_at=now,
                        )
                    )
                    break

    # 7. Activity burst / significant activity change (deterministic baseline comparison)
    # Requires >= 5 confirmed/timed unique txs spanning >= 2 distinct UTC dates so
    # insufficient history never produces a false burst indicator.
    unique_timed_by_hash: dict[str, NormalizedTxRecord] = {}
    for t in timed:
        key = t.tx_hash.lower()
        if key not in unique_timed_by_hash:
            unique_timed_by_hash[key] = t
    unique_timed = sorted(
        unique_timed_by_hash.values(),
        key=lambda t: (
            t.block_timestamp
            if t.block_timestamp is not None and t.block_timestamp.tzinfo is not None
            else (t.block_timestamp.replace(tzinfo=UTC) if t.block_timestamp else now)
        ),
    )
    distinct_days = {
        (
            t.block_timestamp
            if t.block_timestamp.tzinfo is not None
            else t.block_timestamp.replace(tzinfo=UTC)
        ).date()
        for t in unique_timed
        if t.block_timestamp is not None
    }
    if len(unique_timed) >= 5 and len(distinct_days) >= 2:
        latest_ts = unique_timed[-1].block_timestamp
        assert latest_ts is not None
        if latest_ts.tzinfo is None:
            latest_ts = latest_ts.replace(tzinfo=UTC)
        burst_start = latest_ts - timedelta(hours=24)
        recent_txs = [
            t
            for t in unique_timed
            if t.block_timestamp is not None
            and (
                t.block_timestamp
                if t.block_timestamp.tzinfo is not None
                else t.block_timestamp.replace(tzinfo=UTC)
            )
            >= burst_start
        ]
        prior_txs = [
            t
            for t in unique_timed
            if t.block_timestamp is not None
            and (
                t.block_timestamp
                if t.block_timestamp.tzinfo is not None
                else t.block_timestamp.replace(tzinfo=UTC)
            )
            < burst_start
        ]
        if len(recent_txs) >= 4 and prior_txs:
            prior_days = {
                (
                    t.block_timestamp
                    if t.block_timestamp.tzinfo is not None
                    else t.block_timestamp.replace(tzinfo=UTC)
                ).date()
                for t in prior_txs
                if t.block_timestamp is not None
            }
            baseline_daily_avg = Decimal(len(prior_txs)) / Decimal(max(1, len(prior_days)))
            recent_count = Decimal(len(recent_txs))
            if baseline_daily_avg > 0 and recent_count >= baseline_daily_avg * Decimal(3):
                ratio = (recent_count / baseline_daily_avg).quantize(Decimal("0.01"))
                indicators.append(
                    IndicatorObservation(
                        network=network,
                        indicator_type="ACTIVITY_BURST",
                        window_key="24h_vs_prior_baseline",
                        explanation=(
                            f"Observed {len(recent_txs)} unique transaction(s) in the latest "
                            f"24-hour window ending {latest_ts.isoformat()}, which is {ratio}x "
                            f"the prior observed daily average ({baseline_daily_avg:.2f} tx/day "
                            f"across {len(prior_days)} day(s))."
                        ),
                        supporting_tx_hashes=[t.tx_hash for t in recent_txs[:20]],
                        observations={
                            "recent_24h_count": len(recent_txs),
                            "prior_tx_count": len(prior_txs),
                            "prior_active_days": len(prior_days),
                            "baseline_daily_avg": format(baseline_daily_avg.normalize(), "f"),
                            "burst_ratio": format(ratio, "f"),
                            "window_start": burst_start.isoformat(),
                            "window_end": latest_ts.isoformat(),
                        },
                        limitations=list(base_limits),
                        data_source=data_source,
                        provenance_status=ProvenanceStatus.INFERRED,
                        detected_at=now,
                    )
                )

    return indicators
