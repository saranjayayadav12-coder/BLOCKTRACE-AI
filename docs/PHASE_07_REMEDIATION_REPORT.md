# BLOCKTRACE AI — Phase 07 Remediation Report

**Date:** 2026-12-31  
**Source Audit:** [PHASE_07_SCOPE_RECONCILIATION_REPORT.md](file:///c:/BLOCKTRACE%20AI/docs/PHASE_07_SCOPE_RECONCILIATION_REPORT.md)  
**Git Status:** Uncommitted local changes only (no commit, no push, no remote modifications).  
**Phase Gate:** Phase 08 has **not** been started.

---

## Overall Verdict: **VERIFIED (All Scope Reconciliation Findings Closed)**

Every `MISSING`, `PARTIAL`, and `NOT TESTED` finding identified in the Phase 07 Scope Reconciliation Audit has been remediated and verified with real PostgreSQL, Redis, live blockchain providers across all 5 target networks, and automated frontend tests.

---

## 1. Original Audit Findings & Resolution Status

| # | Original Finding | Remediation | Status |
| --- | --- | --- | --- |
| 1 | **Investigation Detail Wallet Panel** (`MISSING`) | Replaced stale placeholder on [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/page.tsx) with a full Linked Wallets panel: fetches & renders linked wallets, links Bitcoin/EVM wallets across all 5 networks, validates addresses client-side, exposes optional `intake_id` association (`listInvestigationIntakes(id)`), prevents duplicate submissions, enforces RBAC (`investigations:write`), displays loading/empty/error/permission states, refreshes audit log after linking, and navigates to `/explorer/[network]/[address]`. Added `intake_id?: string | null` to `linkWalletToInvestigation` in [api-client.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/api-client.ts). | **VERIFIED** |
| 2 | **`ACTIVITY_BURST` Indicator** (`MISSING`) | Implemented deterministic `ACTIVITY_BURST` in [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py) comparing unique timed transactions in the latest 24-hour window against prior observed daily baseline (requires `>= 5` unique timed txs across `>= 2` distinct UTC dates, `>= 4` in latest 24h, and `>= 3x` prior daily average). Tagged `ProvenanceStatus.INFERRED` with full calculation observations and supporting tx hashes. Added 5-scenario unit test (`test_activity_burst_indicator_scenarios`) covering genuine burst, steady activity, insufficient history, duplicates, unconfirmed BTC txs, and determinism. | **VERIFIED** |
| 3 | **Five-Network Live Coverage** (`NOT TESTED` for Polygon/BSC/Arbitrum) | Extended [test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py) to run live profiling, counterparty `UNKNOWN` enforcement, and PostgreSQL persistence across **Bitcoin, Ethereum (`1`), Polygon (`137`), BNB Smart Chain (`56`), and Arbitrum One (`42161`)**. All 5 passed live. | **VERIFIED** |
| 4 | **Race-Safe Wallet Sync & Linking** (`PARTIAL`) | Added PostgreSQL `pg_advisory_xact_lock(hashtextextended(:lock_key, 0))` in `sync_wallet_intelligence()` (`wallet:<net>:<addr>`) and `link_wallet_to_investigation()` (`inv_wallet:<inv_id>:<wallet_id>`) in [service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intelligence/service.py). Verified with 4× concurrent sync + 4× concurrent link in [test_live_intelligence_security.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence_security.py): single `wallet_profiles` row, single `investigation_wallets` row, single `WALLET_LINKED` chained audit event, zero 500s. | **VERIFIED** |
| 5 | **Phase 07 API RBAC Tests** (`PARTIAL`) | Added `test_phase07_http_rbac_and_intake_validation` in [test_live_intelligence_security.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence_security.py) testing unauthenticated (`401`), `VIEWER` write denial (`403`), cross-investigation `GET`/`POST` denial (`403`), cross-case `intake_id` rejection (`400`), and authorized owner link/read (`201`/`200`). | **VERIFIED** |
| 6 | **Phase 07 Frontend Automated Tests** (`NOT TESTED`) | Added [wallet-helpers.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/wallet-helpers.ts) and [wallet-helpers.test.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/wallet-helpers.test.ts) (wired into `apps/web/package.json` `test` script): 6 new unit tests covering all 5 networks, BTC/EVM address validation, duplicate detection (case-insensitive EVM / exact BTC), optional `intake_id` payload, workspace href encoding, and `401`/`403`/`503` error formatting. | **VERIFIED** |

---

## 2. Files Modified / Added

- [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py) *(added `ACTIVITY_BURST` indicator)*
- [service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intelligence/service.py) *(added `pg_advisory_xact_lock` to sync & link)*
- [api-client.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/api-client.ts) *(added optional `intake_id` to `linkWalletToInvestigation`)*
- [wallet-helpers.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/wallet-helpers.ts) *(new)*
- [wallet-helpers.test.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/wallet-helpers.test.ts) *(new)*
- [package.json](file:///c:/BLOCKTRACE%20AI/apps/web/package.json) *(added `src/lib/wallet-helpers.test.ts` to `test`)*
- [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/page.tsx) *(replaced stale placeholder with Linked Wallets panel)*
- [test_intelligence.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_intelligence.py) *(added `test_activity_burst_indicator_scenarios`)*
- [test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py) *(extended live coverage to all 5 networks)*
- [test_live_intelligence_security.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence_security.py) *(new RBAC & PostgreSQL concurrency suite)*
- [PHASE_07_COMPLETION_REPORT.md](file:///c:/BLOCKTRACE%20AI/docs/PHASE_07_COMPLETION_REPORT.md) *(updated)*

**Database Schema Changes:** None (Alembic head remains `0006_create_wallet_intelligence`).

---

## 3. Exact Verification Commands & Results (2026-12-31)

| Gate | Command | Result |
| --- | --- | --- |
| Ruff lint | `uv run ruff check .` | **PASS** (`All checks passed!`) |
| Ruff format | `uv run ruff format --check .` | **PASS** (`125 files already formatted`) |
| Mypy | `uv run mypy apps services scripts` | **PASS** (`Success: no issues found in 82 source files`) |
| Full backend suite | `$env:RUN_LIVE_INTEGRATION="1"; uv run pytest -v --log-cli-level=INFO` | **PASS (single unbroken run):** `collected 64 items` → **`64 passed, 0 failed, 0 skipped, 1 warning in 119.45s (0:01:59)`** (`StarletteDeprecationWarning` at `starlette/testclient.py:1`). |
| Python dependency audit | `uv run pip-audit` | **PASS** (`No known vulnerabilities found`) |
| Frontend tests | `pnpm test` | **PASS** (`19/19 passed`, 4 suites — **helper-level `node --test` only**; no React DOM testing library / jsdom / Vitest installed) |
| Frontend typecheck | `pnpm typecheck` | **PASS** (`5/5 tasks`) |
| Frontend lint | `pnpm lint` | **PASS** (`5/5 tasks`, `--max-warnings 0`) |
| Frontend build | `pnpm build` | **PASS** (includes `/investigations/[id]` & `/explorer/[network]/[address]`) |
| Frontend dependency audit | `pnpm audit` | **PASS** (`No known vulnerabilities found`) |

---

## 4. Network-by-Network Verification Matrix

| Network | Provider Adapter | Balance Retrieval | History / Transfer Retrieval | Persistence | Live Integration Test | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Bitcoin (`bitcoin`) | `blockstream_esplora` | Live | Live (`/address/:addr/txs`, bounded) | Yes | [test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py) PASS | **VERIFIED** |
| Ethereum (`ethereum`, `1`) | `alchemy_evm_rpc` | Live | Live (`alchemy_getAssetTransfers`, bounded) | Yes | [test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py) PASS | **VERIFIED** |
| Polygon (`polygon`, `137`) | `alchemy_evm_rpc` | Live | Live (`alchemy_getAssetTransfers`, bounded) | Yes | [test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py) PASS | **VERIFIED** |
| BNB Smart Chain (`bsc`, `56`) | `alchemy_evm_rpc` | Live | Live (`alchemy_getAssetTransfers`, bounded) | Yes | [test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py) PASS | **VERIFIED** |
| Arbitrum One (`arbitrum`, `42161`) | `alchemy_evm_rpc` | Live | Live (`alchemy_getAssetTransfers`, bounded) | Yes | [test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py) PASS | **VERIFIED** |

---

## 5. Remaining Limitations (Tracked Honestly)

- **Bounded history**: Esplora caps at 2 pages (50 txs) and Alchemy at 25 `from` + 25 `to` transfers per sync (`history_complete=false` when truncated).
- **Deferred Phase 14**: Ed25519/KMS asymmetric checkpoint signing, automated off-site/WORM checkpoint retention, Object Lock-enabled evidence bucket migration, evidence versioning & retention policies.
- **Deferred Phase 19**: Production TLS, automated encrypted off-host backups, production secrets management, backup restoration verification, final security hardening, `StarletteDeprecationWarning` cleanup.
- **Unresolved mandatory Phase 07 findings:** None.
