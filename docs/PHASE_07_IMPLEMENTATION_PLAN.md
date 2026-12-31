# BLOCKTRACE AI — Phase 07 Implementation Plan
## Wallet & Transaction Intelligence Engine

**Date:** 2026-12-31  
**Problem Statement:** SIH26183  
**Phase:** 07 of 20  
**Architecture:** Modular Monolith (existing FastAPI + Next.js 15 + PostgreSQL + Redis + RustFS)  
**Git Rule:** Local uncommitted changes only (no commit, no push, no remote modifications).

---

## 1. Existing Reusable Components (Audit Summary)

- **Provenance & network enums** ([provenance.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/core/provenance.py)): `ProvenanceStatus` (`LIVE`, `VERIFIED`, `INFERRED`, `DEMONSTRATION`, `UNAVAILABLE`), `ChainNetwork` (`ethereum`, `bitcoin`, `polygon`, `bsc`, `arbitrum`), `ChainModel` (`EVM_ACCOUNT`, `BITCOIN_UTXO`).
- **Address & transaction validators** (`apps/api/app/modules/intake/validation.py`): strict EVM EIP-55 checksum / 20-byte & Bitcoin Base58/Bech32 validation + tx hash validation.
- **Blockchain provider layer** (`services/blockchain/`):
  - `http.py`: SSRF-safe HTTPS client with timeouts, bounded retries (`429`/`502`/`503`/`504`), `follow_redirects=False`, streaming size cap (`2 MiB`).
  - `blockstream.py`: Blockstream Esplora REST adapter (`get_latest_block`, `get_address_info`, `get_transaction`).
  - `alchemy_evm.py`: Alchemy JSON-RPC adapter for `ethereum` (`1`), `polygon` (`137`), `bsc` (`56`), `arbitrum` (`42161`) with `eth_chainId` verification.
  - `models.py`: exact-integer satoshi/wei models + `Decimal` string formatters (`satoshis_to_btc_str`, `wei_to_native_str`), `ProviderMetadata`.
  - `registry.py`: `BlockchainProviderRegistry`.
- **Auth & RBAC** (`apps/api/app/modules/auth/`): server-side sessions, CSRF/Origin checks, `Permission.INTELLIGENCE_READ`, `Permission.INTELLIGENCE_ANALYZE`, `Permission.INVESTIGATIONS_WRITE`.
- **Investigations & audit hash chain** (`apps/api/app/modules/investigations/`): ownership enforcement, optimistic locking, per-investigation SHA-256 hash chain (`_record_event`).
- **Redis rate-limiting & caching** (`apps/api/app/core/redis.py`).
- **Frontend shell & design system**: `@blocktrace/ui` (`ProvenanceBadge`, panels, tokens), [explorer/page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/explorer/page.tsx), [api-client.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/api-client.ts), [index.ts](file:///c:/BLOCKTRACE%20AI/packages/shared-types/src/index.ts).

---

## 2. Missing Capabilities (Phase 07 Scope)

1. **Provider history & transfer methods**:
   - Blockstream: `GET /address/:address/txs` (bounded pagination via `last_seen_txid`, max pages enforced).
   - Alchemy EVM: `alchemy_getAssetTransfers` (bounded `maxCount`, `category: ["external", "erc20"]`, directional `fromAddress`/`toAddress`) with graceful fallback to unavailable/partial notice if plan/network restricts it.
2. **Wallet Intelligence Profiling** (`services/intelligence/profiler.py`): account-based (EVM) vs UTXO (Bitcoin) profiles distinguishing zero balance, unavailable balance, unsupported data, and provider failure.
3. **Transaction History Normalization** (`services/intelligence/normalizer.py`): exact integer/Decimal arithmetic (no floats), preserving raw chain-specific fields (`inputs`/`outputs` vs `gas_used`/`nonce`/`receipt_status`), explicit `history_complete: bool` & `limitations`.
4. **Token Transfer Intelligence**: ERC-20 transfers from `alchemy_getAssetTransfers` with contract address, symbol/name/decimals only when returned by provider (never invented), log/unique index, provenance.
5. **Chronological Wallet Activity Timeline**: UTC-ordered, deduplicated, paginated mix of incoming/outgoing txs, token transfers, and current balance observation (never fabricating historical balance snapshots). Handles unconfirmed Bitcoin txs.
6. **Counterparty Intelligence**: aggregated observed interacting addresses with tx count, direction counts, exact integer/Decimal totals, first/last seen, related tx hashes. Identity strictly remains `UNKNOWN` (exchange attribution belongs to Phase 10).
7. **Explainable Basic Intelligence Indicators** (`services/intelligence/indicators.py`): transparent rule-based observations (high tx frequency, repeated counterparty, rapid outgoing after incoming, unusually large transfer relative to observed history, repeated failed txs, activity burst/change, fund fragmentation). Zero arbitrary risk scores, zero fraud labels.
8. **PostgreSQL Persistence** (additive migration `0006_create_wallet_intelligence.py`):
   - `wallet_profiles` (unique `(network, address_normalized)`)
   - `investigation_wallets` (links investigations & optional intake submissions to wallets, unique `(investigation_id, wallet_profile_id)`)
   - `blockchain_transactions` (unique `(network, tx_hash)`)
   - `token_transfers` (unique `(network, tx_hash, transfer_key)`)
   - `counterparty_relationships` (unique `(wallet_profile_id, counterparty_address)`)
   - `wallet_activity_observations` (unique `(wallet_profile_id, observation_key)`)
   - `intelligence_indicators` (unique `(wallet_profile_id, indicator_type, window_key)`)
   - `provider_retrieval_logs` (audit/freshness metadata for bounded caching & provenance)
9. **Versioned FastAPI Module** (`apps/api/app/modules/intelligence/`):
   - `GET /api/v1/intelligence/wallets/{network}/{address}`
   - `GET /api/v1/intelligence/wallets/{network}/{address}/transactions`
   - `GET /api/v1/intelligence/wallets/{network}/{address}/transfers`
   - `GET /api/v1/intelligence/wallets/{network}/{address}/counterparties`
   - `GET /api/v1/intelligence/wallets/{network}/{address}/timeline`
   - `GET /api/v1/intelligence/wallets/{network}/{address}/indicators`
   - `POST /api/v1/investigations/{investigation_id}/wallets`
   - `GET /api/v1/investigations/{investigation_id}/wallets`
10. **Frontend Forensic Experience**:
    - Dedicated Wallet Intelligence page at `/explorer/[network]/[address]` (linked from Explorer & Investigation Detail).
    - Investigation Detail wallet panel allowing investigators to link a wallet (with optional intake link) and jump straight into its intelligence workspace.
    - Zero fake charts, zero fake stats, honest empty/partial/error/provenance states.

---

## 3. Provider Capabilities & Honest Limitations

| Network | Provider | Balance / Tip | Tx History | ERC-20 Transfers | Known Limitations |
| --- | --- | --- | --- | --- | --- |
| `bitcoin` | `blockstream_esplora` | Live (`/address/:addr`) | Bounded Esplora `/address/:addr/txs` (25 txs/page, capped) | N/A (`BITCOIN_UTXO`) | Public tier rate-limited (`HTTP 429`); capped page depth means `history_complete=false` for high-tx wallets |
| `ethereum` (`1`) | `alchemy_evm_rpc` | Live (`eth_getBalance`) | Bounded `alchemy_getAssetTransfers` (`external`) | Bounded `alchemy_getAssetTransfers` (`erc20`) | Subject to Alchemy CU limits; `maxCount` caps returned history (`history_complete=false` when truncated); metadata may be null |
| `polygon` (`137`) | `alchemy_evm_rpc` | Live (`eth_getBalance`) | Bounded `alchemy_getAssetTransfers` | Bounded `alchemy_getAssetTransfers` | Same as Ethereum |
| `bsc` (`56`) | `alchemy_evm_rpc` | Live (`eth_getBalance`) | Bounded `alchemy_getAssetTransfers` | Bounded `alchemy_getAssetTransfers` | Note: if Alchemy tier restricts `alchemy_getAssetTransfers` on BSC, adapter reports `UNAVAILABLE` honestly |
| `arbitrum` (`42161`) | `alchemy_evm_rpc` | Live (`eth_getBalance`) | Bounded `alchemy_getAssetTransfers` | Bounded `alchemy_getAssetTransfers` | Same as Ethereum |

---

## 4. Strict Phase Boundaries & Deferred Security Requirements

**Not implemented in Phase 07:**
- Multi-hop autonomous fund tracing (Phase 08)
- Interactive intelligence graph (Phase 09)
- Exchange attribution engine (Phase 10)
- Autonomous AI investigation agents (Phase 11)
- Advanced explainable risk scoring (Phase 12)
- Cross-case intelligence network (Phase 13)
- Full digital evidence vault enhancements (Phase 14)

**Explicitly tracked deferred security requirements:**
- **Phase 14 — Digital Evidence Vault:** Ed25519/KMS asymmetric checkpoint signing, automated off-site/WORM checkpoint retention, Object Lock-enabled evidence bucket migration, evidence versioning & retention policies.
- **Phase 19 — System Integration & Hardening:** Production TLS, automated encrypted off-host backups, production secrets management, backup restoration verification, final security hardening, `StarletteDeprecationWarning` cleanup.

---

## 5. Milestones & Verification Strategy

1. **M1:** Repository audit & `PHASE_07_IMPLEMENTATION_PLAN.md` *(complete)*
2. **M2–M3:** Extend `services/blockchain/` (Esplora addr txs + Alchemy `alchemy_getAssetTransfers`) + `services/intelligence/` wallet profiler & tx normalizer.
3. **M4–M6:** Token transfers, chronological timeline, counterparty aggregation (`UNKNOWN` identity), and explainable basic indicators.
4. **M7:** PostgreSQL models, additive migration `0006_create_wallet_intelligence.py` (tested up/down on isolated DB + applied to dev DB), service layer with safe upserts & Redis caching/rate-limiting, versioned API endpoints, investigation audit-event integration.
5. **M8:** Frontend `/explorer/[network]/[address]` workspace + Investigation Detail wallet linking panel + typed shared types & API client.
6. **M9:** Unit tests, live PG/Redis integration tests, live Blockstream & Alchemy tests, frontend tests.
7. **M10:** Full regression gates (`ruff`, `mypy`, `pytest`, `pip-audit`, `pnpm test/typecheck/lint/build/audit`) + `docs/PHASE_07_COMPLETION_REPORT.md`.
