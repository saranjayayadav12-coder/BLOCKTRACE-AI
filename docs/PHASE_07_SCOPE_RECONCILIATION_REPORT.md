# BLOCKTRACE AI — Phase 07 Scope Reconciliation Audit Report

**Date:** 2026-12-31  
**Mode:** Read-only audit (zero application code modified, zero destructive migrations, zero Git commits/pushes, Phase 08 not started).  
**Documents Compared:**
- [PHASE_07_IMPLEMENTATION_PLAN.md](file:///c:/BLOCKTRACE%20AI/docs/PHASE_07_IMPLEMENTATION_PLAN.md)
- [PHASE_07_COMPLETION_REPORT.md](file:///c:/BLOCKTRACE%20AI/docs/PHASE_07_COMPLETION_REPORT.md)
- Actual source code and live test execution (`$env:RUN_LIVE_INTEGRATION="1"; uv run pytest -v`).

---

## Overall Reconciliation Verdict: **REQUIRES REMEDIATION BEFORE FULL ACCEPTANCE**

While the core backend intelligence engine, PostgreSQL persistence, Alembic migration `0006`, Bitcoin/Ethereum live integrations, wallet workspace UI (`/explorer/[network]/[address]`), and all `61/61` backend tests pass, this audit found **4 genuine gaps** between the Phase 07 implementation plan and the actual implementation/verification:

1. **MISSING:** Investigation Detail wallet panel on [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/page.tsx) (still renders the stale placeholder).
2. **MISSING:** `ACTIVITY_BURST` / activity-change indicator in [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py) (only 6 of 7 planned indicators implemented).
3. **NOT TESTED (Phase 07 live):** Polygon (`137`), BNB Smart Chain (`56`), and Arbitrum One (`42161`) have not been live-tested for Phase 07 `alchemy_getAssetTransfers` / wallet-intelligence sync (only Bitcoin and Ethereum were live-tested in Phase 07).
4. **PARTIAL:** Concurrent first-time wallet sync (`sync_wallet_intelligence()`) and concurrent `link_wallet_to_investigation()` use check-then-insert without advisory lock / `on_conflict_do_update`, and no dedicated HTTP RBAC test suite covers the new `/api/v1/intelligence/*` and `/api/v1/investigations/{id}/wallets` endpoints.

---

## 1. Investigation Detail Wallet Panel

| Planned Requirement | Actual Implementation Location | Test Evidence | Status |
| --- | --- | --- | --- |
| View linked wallets on Investigation Detail page | [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/page.tsx#L246-L248) & [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/page.tsx#L512-L513) — still shows stale placeholder `"No wallets associated" / "Suspect wallet intake and validation will be implemented in a subsequent phase."` Does not call `fetchInvestigationWallets`. | None | **MISSING** |
| Link a wallet to an investigation from UI | Backend `POST /api/v1/investigations/{investigation_id}/wallets` ([router.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intelligence/router.py)) and client helper `linkWalletToInvestigation` ([api-client.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/api-client.ts)) exist, **but are not wired into the Investigation Detail UI**. | Backend service tested in [test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py); UI absent | **MISSING** |
| Optionally associate an intake submission (`intake_id`) | Supported in backend schema `LinkInvestigationWalletRequest` & service `link_wallet_to_investigation()`, **not exposed** in `api-client.ts` `linkWalletToInvestigation` payload type or UI. | Backend FK schema verified via migration `0006` | **PARTIAL** |
| Navigate to wallet intelligence workspace from Investigation Detail | Link exists on [explorer/page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/explorer/page.tsx) and counterparty rows in [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/explorer/[network]/[address]/page.tsx), **absent** on Investigation Detail page. | None on Investigation Detail | **MISSING** |

---

## 2. Activity Burst / Change Indicator

| Planned Requirement | Actual Implementation Location | Test Evidence | Status |
| --- | --- | --- | --- |
| `HIGH_TX_FREQUENCY` | [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py#L588) | Implemented | **VERIFIED** |
| `REPEATED_COUNTERPARTY` | [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py#L614) | Tested in [test_intelligence.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_intelligence.py) | **VERIFIED** |
| `RAPID_OUTGOING_AFTER_INCOMING` | [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py#L658) | Tested in [test_intelligence.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_intelligence.py) | **VERIFIED** |
| `UNUSUALLY_LARGE_TRANSFER` | [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py#L698) | Tested in [test_intelligence.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_intelligence.py) | **VERIFIED** |
| `REPEATED_FAILED_TXS` | [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py#L724) | Implemented | **VERIFIED** |
| `FUND_FRAGMENTATION` | [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py#L748) & [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py#L787) | Implemented | **VERIFIED** |
| `ACTIVITY_BURST` (significant activity change / burst) | **Not implemented** (omitted from `compute_basic_indicators()` in [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py)). Listed in `PHASE_07_IMPLEMENTATION_PLAN.md` but absent from code and completion report. | None | **MISSING** |

---

## 3. Five-Network Coverage Matrix

| Network | Provider Adapter | API Support | DB Persistence | Phase 06 Basic RPC Live | Phase 07 Intelligence / Transfers Live | Status |
| --- | --- | --- | --- | --- | --- | --- |
| Bitcoin (`bitcoin`) | [blockstream.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/blockstream.py) | Yes | Yes | Yes | Yes ([test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py)) | **VERIFIED** |
| Ethereum (`ethereum`, `1`) | [alchemy_evm.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/alchemy_evm.py) | Yes | Yes | Yes | Yes ([test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py)) | **VERIFIED** |
| Polygon (`polygon`, `137`) | [alchemy_evm.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/alchemy_evm.py) | Yes | Yes | Yes | **Not run** | **NOT TESTED** |
| BNB Smart Chain (`bsc`, `56`) | [alchemy_evm.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/alchemy_evm.py) | Yes | Yes | Yes | **Not run** | **NOT TESTED** |
| Arbitrum One (`arbitrum`, `42161`) | [alchemy_evm.py](file:///c:/BLOCKTRACE%20AI/services/blockchain/alchemy_evm.py) | Yes | Yes | Yes | **Not run** | **NOT TESTED** |

> [!NOTE]
> Polygon, BSC, and Arbitrum are wired into `EVM_CHAIN_CONFIG` and passed Phase 06 basic RPC checks (`eth_chainId`, latest block, tx, receipt, balance), but their Phase 07 `alchemy_getAssetTransfers` compatibility and wallet-intelligence persistence have **not** been live-tested yet.

---

## 4. Full Backend Regression (Fresh Execution — 2026-12-31)

Command executed:
```powershell
$env:RUN_LIVE_INTEGRATION="1"
uv run pytest -v
```

Exact output:
- **Collected:** `61 items`
- **Passed:** `61`
- **Failed:** `0`
- **Skipped:** `0`
- **Warnings:** `1` (`StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.` at `starlette/testclient.py:1`)
- **Duration:** `124.70s (0:02:04)`

Suites executed:
- `tests/integration/test_live_audit_chain.py`: `3/3` PASS
- `tests/integration/test_live_blockchain.py`: `2/2` PASS
- `tests/integration/test_live_infrastructure.py`: `3/3` PASS
- `tests/integration/test_live_intake_audit_chain.py`: `2/2` PASS
- `tests/integration/test_live_intelligence.py`: `1/1` PASS
- `tests/integration/test_live_migrations.py`: `1/1` PASS
- `apps/api/tests/test_auth.py`: `7/7` PASS
- `apps/api/tests/test_blockchain.py`: `6/6` PASS
- `apps/api/tests/test_checkpoint_security.py`: `2/2` PASS
- `apps/api/tests/test_forensic_integrity.py`: `4/4` PASS
- `apps/api/tests/test_foundation.py`: `17/17` PASS
- `apps/api/tests/test_intake.py`: `6/6` PASS
- `apps/api/tests/test_intelligence.py`: `4/4` PASS
- `apps/api/tests/test_investigations.py`: `3/3` PASS

---

## 5. Data Integrity & Security Audit

| Requirement | Actual Implementation Location | Test Evidence | Status |
| --- | --- | --- | --- |
| Duplicate transaction prevention | `uq_blockchain_tx_net_hash` + `pg_insert(...).on_conflict_do_update(...)` in [service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intelligence/service.py#L311) | Schema + upsert verified via live BTC/ETH sync | **VERIFIED** |
| Token transfer uniqueness | `uq_token_transfers_net_tx_key` + `pg_insert(...).on_conflict_do_update(...)` in [service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intelligence/service.py#L361) | Schema + upsert implemented | **VERIFIED** |
| Concurrent wallet synchronization idempotency | `sync_wallet_intelligence()` in [service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intelligence/service.py) uses check-then-insert (`_get_existing_wallet` → `session.add(wallet)`) **without** `pg_advisory_xact_lock`, `SELECT ... FOR UPDATE`, or `IntegrityError` handling. Same race exists for concurrent `delete()` + `add()` on derived snapshots and check-then-insert in `link_wallet_to_investigation()`. | No concurrency test for wallet sync yet | **PARTIAL** |
| Investigation ownership & RBAC | `router.py` uses `Permission.INTELLIGENCE_READ`, `INVESTIGATIONS_READ`, `INVESTIGATIONS_WRITE`; `service.py` checks `can_view_investigation()` and `can_modify_investigation()` ([service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intelligence/service.py#L903), [service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intelligence/service.py#L970)). | No dedicated HTTP RBAC test for Phase 07 endpoints yet | **PARTIAL** |
| `WALLET_LINKED` audit atomicity | `link_wallet_to_investigation()` calls `_record_event(..., event_type=InvestigationEventType.WALLET_LINKED, ...)` in the same SQLAlchemy session/transaction before `router.py` commits ([service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intelligence/service.py#L932-L933)). | Verified in [test_live_intelligence.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intelligence.py) (`verify_investigation_audit_chain` PASS) | **VERIFIED** |
| Migration `0006` compatibility | [0006_create_wallet_intelligence.py](file:///c:/BLOCKTRACE%20AI/apps/api/alembic/versions/0006_create_wallet_intelligence.py) chains cleanly from `0005_add_intake_audit_hash_chain`. | Verified `base → 0003 → legacy row → 0004 → 0005 → 0006 → downgrade 0003 → re-upgrade 0006` in [test_live_migrations.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_migrations.py) | **VERIFIED** |
| Phase 07 frontend automated tests | No Phase 07-specific frontend tests exist (only the 13 pre-existing navigation/auth/investigation helper tests). | Build/typecheck/lint pass only | **NOT TESTED** |

---

## 6. Recommended Remediation Scope (Before Declaring Full Acceptance)

1. Wire **Linked Wallets** panel on [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/page.tsx) (view linked wallets, link wallet form, optional `intake_id` selector, link to `/explorer/[network]/[address]`), and add `intake_id?: string | null` to `linkWalletToInvestigation` in [api-client.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/api-client.ts).
2. Implement `ACTIVITY_BURST` indicator in [analytics.py](file:///c:/BLOCKTRACE%20AI/services/intelligence/analytics.py) with unit test coverage in [test_intelligence.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_intelligence.py).
3. Add per-wallet `pg_advisory_xact_lock` (or `on_conflict_do_update` + `on_conflict_do_nothing`) to `sync_wallet_intelligence()` and `link_wallet_to_investigation()` in [service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intelligence/service.py) plus a real PostgreSQL concurrency test.
4. Run live Phase 07 `alchemy_getAssetTransfers` verification against Polygon (`137`), BSC (`56`), and Arbitrum One (`42161`) and record honest support/limitation status for each.
5. Add targeted HTTP RBAC tests for `/api/v1/intelligence/*` and `/api/v1/investigations/{id}/wallets` and minimal frontend tests for Phase 07 helpers.
