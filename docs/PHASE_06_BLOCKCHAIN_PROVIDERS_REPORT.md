# BLOCKTRACE AI — Phase 06: Blockchain Provider Integration Report

**Date:** 2026-12-30  
**Scope:** Production-oriented, provenance-aware blockchain provider gateway for Bitcoin (UTXO) and EVM (account-based) networks, authenticated API endpoints, and real Explorer UI.  
**Git Status:** Uncommitted local changes only (no commit, no push, no remote modifications).  
**Phase Gate:** Phase 07 has **not** been started.

---

## 1. Architecture Implemented

Clean modular-monolith extension reusing existing `ChainNetwork`, `ChainModel`, and `ProvenanceStatus` enums and Phase 05 address/transaction validation:

- **Config** ([config.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/core/config.py), [.env.example](file:///c:/BLOCKTRACE%20AI/.env.example)):
  - Added `blockchain_request_timeout_seconds` (`10.0`), `blockchain_max_retries` (`2`), `blockchain_max_response_bytes` (`2_097_152`), `blockstream_enabled` (`true`), `alchemy_enabled` (`true`).
  - Existing `blockstream_api_base_url` and `alchemy_api_key` (`SecretStr`) preserved. Zero hardcoded keys, zero frontend secret exposure.
- **Provider Domain Package (`services/blockchain/`)**:
  - [errors.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/errors.py): Credential-safe typed error hierarchy (`ProviderNotConfiguredError`, `InvalidBlockchainIdentifierError`, `ResourceNotFoundError`, `ProviderRateLimitError`, `ProviderTimeoutError`, `ProviderUnavailableError`, `ProviderInvalidResponseError`, `UnsupportedNetworkError`).
  - [models.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/models.py): Pydantic v2 normalized models preserving chain-specific semantics (`BitcoinAddressInfo`, `BitcoinTransaction` with `inputs`/`outputs`, `EvmAddressInfo`, `EvmTransaction` with receipt status, `NormalizedBlock`, `ProviderMetadata` with `NORMALIZATION_VERSION = "1.0.0"`). Exact integer satoshis/wei + `Decimal` string conversions (zero floats).
  - [http.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/http.py): Async `httpx` wrapper enforcing HTTPS, SSRF host/IP blocking, explicit timeouts, bounded retries with exponential backoff + jitter on `429`/`502`/`503`/`504`, `follow_redirects=False`, and streaming response-size caps.
  - [blockstream.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/blockstream.py): Blockstream Esplora REST adapter for Bitcoin mainnet.
  - [alchemy_evm.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/alchemy_evm.py): Alchemy JSON-RPC adapter for Ethereum, Polygon, BNB Smart Chain, and Arbitrum with strict `eth_chainId` cross-chain verification.
  - [registry.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/registry.py): Centralized provider registry reporting honest `LIVE` / `UNAVAILABLE` configuration and health probe status.
- **FastAPI Module** ([router.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/blockchain/router.py), registered in [main.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/main.py)).

---

## 2. Providers Selected & Rationale

1. **Bitcoin — Blockstream Esplora REST API (`https://blockstream.info/api`)**
   - Public, zero-API-key read access for Bitcoin mainnet (`/blocks/tip/height`, `/blocks/tip/hash`, `/block/:hash`, `/address/:address`, `/tx/:txid`).
   - Clean UTXO model (`vin`/`vout`, satoshis). Rate-limited on public tier (HTTP `429`); self-hosted/enterprise URL configurable via `BLOCKSTREAM_API_BASE_URL`.
2. **EVM — Alchemy JSON-RPC (`https://<subdomain>.g.alchemy.com/v2/<ALCHEMY_API_KEY>`)**
   - Single consistent JSON-RPC interface covering all 4 target EVM networks (`eth-mainnet` `1`, `polygon-mainnet` `137`, `bnb-mainnet` `56`, `arb-mainnet` `42161`).
   - Compute-unit (CU) rate limits returning HTTP `429`. Requires `ALCHEMY_API_KEY` (never exposed in logs, errors, or browser bundles).

---

## 3. Supported Network Matrix (Final Live Audit — 2026-12-31)

| Network | Model | Provider | Configured | Live Verification Result | Status |
| --- | --- | --- | --- | --- | --- |
| `bitcoin` | `BITCOIN_UTXO` | `blockstream_esplora` | **Yes** | Tip height `982350` (`1531 ms`, `3175` txs, `1755961` B), genesis addr `57.96018192 BTC` (`68148` txs), genesis tx (`block_height=0`), invalid addr & 404 rejected; 429 retry recovery (`2` attempts) & exhaustion (`3` attempts → `ProviderRateLimitError`) verified | **LIVE / PASS** |
| `ethereum` (`1`) | `EVM_ACCOUNT` | `alchemy_evm_rpc` | **Yes** | `eth_chainId=1`, tip block `26745531` (`2531 ms`, `296` txs), tx `0x7bf9d855efe6236d...` (`SUCCESS`, `gas_used=150480`), balance `0.553020238277941662 ETH` | **LIVE / PASS** |
| `polygon` (`137`) | `EVM_ACCOUNT` | `alchemy_evm_rpc` | **Yes** | `eth_chainId=137`, tip block `99971594` (`1953 ms`, `95` txs), tx `0x03661debb2a62e29...` (`SUCCESS`, `gas_used=103336`), balance `3494.074738325699096807 POL` | **LIVE / PASS** |
| `bsc` (`56`) | `EVM_ACCOUNT` | `alchemy_evm_rpc` | **Yes** | `eth_chainId=56`, tip block `142432690` (`2453 ms`, `68` txs), tx `0xf4abfbe303c25ab5...` (`SUCCESS`, `gas_used=51840`), balance `0 BNB` | **LIVE / PASS** |
| `arbitrum` (`42161`) | `EVM_ACCOUNT` | `alchemy_evm_rpc` | **Yes** | `eth_chainId=42161`, tip block `538153524` (`1844 ms`, `7` txs), tx `0xbb0b6ee5ca40432e...` (`SUCCESS`, `gas_used=0`), balance `0 ETH` | **LIVE / PASS** |

---

## 4. APIs Implemented

All endpoints require authentication with `Permission.INTELLIGENCE_READ` (returns `401` unauthenticated):

- `GET /api/v1/blockchain/networks`
- `GET /api/v1/blockchain/providers/health`
- `GET /api/v1/blockchain/{network}/blocks/latest`
- `GET /api/v1/blockchain/{network}/addresses/{address}`
- `GET /api/v1/blockchain/{network}/transactions/{tx_hash}`

Error mapping: `400` (invalid identifier/unsupported network), `404` (not found), `429` (rate limit), `502` (malformed/oversized/chain-mismatch), `503` (unconfigured/unavailable), `504` (timeout).

---

## 5. Database Changes

None. Phase 06 is a stateless provider gateway with zero speculative migrations or tables. Alembic head remains `0003_create_victim_intake`.

---

## 6. Frontend Changes

- Added typed shared interfaces in [index.ts](file:///c:/BLOCKTRACE%20AI/packages/shared-types/src/index.ts).
- Added API client helpers in [api-client.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/api-client.ts).
- Replaced placeholder [explorer/page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/explorer/page.tsx) with real **Blockchain Explorer**: network status matrix, live `Check Provider Health` probe, live block/address/transaction lookup, canonical `ProvenanceBadge`, retrieval timestamp, provider name, limitations list, and honest error/unconfigured states.

---

## 7. Verification & Quality Gates

| Gate | Status | Result |
| --- | --- | --- |
| Ruff check | **PASS** | `All checks passed!` |
| Ruff format | **PASS** | `92 files already formatted` |
| Mypy | **PASS** | `Success: no issues found in 65 source files` |
| Pytest (`RUN_LIVE_INTEGRATION=1`) | **PASS** | **44 passed, 0 failed, 0 skipped, 1 warning** (`18.84s`) — all 3 `test_live_infrastructure.py` tests (`/health`, `/ready`, PG/Redis/RustFS), both live blockchain tests, and all Phase 01–06 tests passed |
| Live Blockstream Bitcoin + 429 audit | **PASS** | Real mainnet tip (`982350`), genesis block/addr/tx, invalid addr & 404, 429 retry recovery (`2` attempts) & exhaustion (`3` attempts → `ProviderRateLimitError`) |
| Live Alchemy EVM (all 4 networks) | **PASS** | Ethereum (`1`), Polygon (`137`), BSC (`56`), and Arbitrum (`42161`) all verified live (chain ID, block, tx, receipt, balance; zero key exposure) |
| Frontend tests / typecheck / lint / build | **PASS** | `test` `13/13`, `typecheck` `5/5`, `lint` `5/5` (`--max-warnings 0`), `build` `18/18` static pages |

---

## 8. Security Findings & Controls Verified

- **SSRF protection:** Provider base URLs must use `https://`; `localhost`, `127.0.0.1`, private/reserved/link-local IPs (`169.254.169.254`, `10.0.0.1`), and `metadata.google.internal` are rejected. No arbitrary URLs accepted from frontend requests.
- **No secret leakage:** `ALCHEMY_API_KEY` never appears in API responses, logs, or raised exception messages (verified by unit test).
- **Bounded resources:** Explicit timeouts, `max_retries=2`, `max_response_bytes=2 MiB` streaming cap, `follow_redirects=False`.
- **Cross-chain integrity:** EVM adapter verifies `eth_chainId` matches expected chain ID before returning data.
- **Financial precision:** Exact integers (satoshis/wei) + `Decimal` strings only; zero float math.

---

## 9. Remaining Limitations

- **Public Blockstream tier:** Rate-limited (`HTTP 429`); high-volume production requires dedicated/self-hosted Esplora.
- **No address/tx tracing or exchange attribution yet:** Those belong to subsequent phases.
- **Upstream Python warning:** `StarletteDeprecationWarning` (`starlette/testclient.py:41`) remains unsuppressed.
