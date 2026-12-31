# BLOCKTRACE AI — Phase 07 Final UI Cleanup Report

**Date:** 2026-12-31  
**Scope:** Strictly scoped remediation of the two remaining Phase 07 UI defects identified in [PHASE_07_FINAL_BROWSER_VERIFICATION_REPORT.md](file:///c:/BLOCKTRACE%20AI/docs/PHASE_07_FINAL_BROWSER_VERIFICATION_REPORT.md).  
**Git Status:** Uncommitted local changes only (no commit, no push, no remote modifications).  
**Phase Gate:** Phase 08 has **not** been started.

---

## 1. Original Issues & Root Causes

### Fix A — Incorrect `UNAVAILABLE` Provenance Badge on `Linked Wallets` KPI
- **Root Cause:** In [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/page.tsx#L346-L354), the `Linked Wallets` `<MetricDisplay>` still rendered a **hardcoded** `badge={<ProvenanceBadge status="UNAVAILABLE" />}` left over from the pre-Phase-07 placeholder. It ignored the actual `linkedWallets` rows returned by PostgreSQL + the Phase 07 API (`wallet.provenance_status`, `wallet.history_complete`), as well as `walletsLoading` and `walletsError`.
- **Correction:** Added pure helper `deriveLinkedWalletsKpi(linked, { loading, error })` in [wallet-helpers.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/wallet-helpers.ts) and wired it into `<MetricDisplay label="Linked Wallets" ... />`. Zero backend changes or database migrations were needed because `WalletProfile` already returns `provenance_status`, `balance_status`, `history_complete`, and `retrieved_at` from PostgreSQL.

### Provenance Calculation & Mapping Rules
- API error (`walletsError`) → `UNAVAILABLE` (`"Wallet lookup unavailable"`).
- Loading (`walletsLoading`) → no badge (`"Loading linked wallets…"`).
- Zero linked wallets → no badge (`"No wallets linked yet"`). Never mislabels empty as `LIVE` or `UNAVAILABLE`.
- All linked wallets `VERIFIED` → `VERIFIED` (`"<N> verified"` + partial-history suffix if applicable).
- All linked wallets `LIVE` (or mix of `LIVE`/`VERIFIED`) → `LIVE` (`"<N> synced from provider"` or `"<L> live, <V> verified"` + partial-history suffix when `history_complete === false`).
- All linked wallets `UNAVAILABLE` (or missing/unknown provenance) → `UNAVAILABLE` (fails closed).
- Mixed `LIVE`/`VERIFIED` + `UNAVAILABLE` → `UNAVAILABLE` (`"<S> live, <U> unavailable"` + partial-history suffix) — never falsely presents a partially-unavailable set as fully `LIVE`.

### Fix B — Four Form Inputs Missing HTML `id` / `name` / `htmlFor` Attributes
All four affected inputs were located in the **Link Wallet to Investigation** form in [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/page.tsx):

| Control | Added `id` | Added `name` | Added Label |
| --- | --- | --- | --- |
| Network `<Select>` | `link-wallet-network` | `wallet_network` | `<label htmlFor="link-wallet-network">Network</label>` |
| Wallet Address `<Input>` | `link-wallet-address` | `wallet_address` | `<label htmlFor="link-wallet-address">Wallet Address</label>` |
| Optional Intake `<Select>` | `link-wallet-intake-id` | `intake_id` | `<label htmlFor="link-wallet-intake-id">Intake Submission (Optional)</label>` |
| Forensic Notes `<Input>` | `link-wallet-notes` | `wallet_notes` | `<label htmlFor="link-wallet-notes">Forensic Notes (Optional)</label>` |

Existing React state, validation, duplicate prevention, keyboard navigation, and API payload contracts remain unchanged.

---

## 2. Modified Files

- [wallet-helpers.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/wallet-helpers.ts) *(added `deriveLinkedWalletsKpi()` and `LinkedWalletsKpiSummary`)*
- [wallet-helpers.test.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/wallet-helpers.test.ts) *(added 9-case test covering empty, single `LIVE`, partial history, `UNAVAILABLE`, mixed states, all `VERIFIED`, API error, missing/null provenance, and loading)*
- [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/page.tsx) *(wired `deriveLinkedWalletsKpi()` to KPI card; added `id`/`name`/`<label htmlFor>` to all 4 Link Wallet form controls)*

No backend files, migrations, or dependencies were modified.

---

## 3. Verification Results (2026-12-31)

| Gate | Command | Result |
| --- | --- | --- |
| Frontend tests | `pnpm test` | **PASS** (`20/20 passed`, 4 suites — helper-level `node --test`) |
| Frontend typecheck | `pnpm typecheck` | **PASS** (`5/5 tasks`) |
| Frontend lint | `pnpm lint` | **PASS** (`5/5 tasks`, `--max-warnings 0`) |
| Frontend production build | `pnpm build` | **PASS** (includes `/investigations/[id]` & `/explorer/[network]/[address]`) |
| Frontend dependency audit | `pnpm audit` | **PASS** (`No known vulnerabilities found`) |
| Backend suites | *Untouched in this pass* | Prior verified baseline remains `64/64` (`ruff`, `mypy`, `pip-audit` clean; see [PHASE_07_FINAL_ACCEPTANCE_REPORT.md](file:///c:/BLOCKTRACE%20AI/docs/PHASE_07_FINAL_ACCEPTANCE_REPORT.md)) |

### Browser Verification Status
- Full interactive browser verification of all 7 Phase 07 scenarios completed in the immediately preceding step ([PHASE_07_FINAL_BROWSER_VERIFICATION_REPORT.md](file:///c:/BLOCKTRACE%20AI/docs/PHASE_07_FINAL_BROWSER_VERIFICATION_REPORT.md)).
- A fresh browser re-capture of these two small UI edits was not executed in this turn (production build, typecheck, lint, and unit tests all passed).

---

## 4. Remaining Limitations

- **Stale timestamp badge**: The current `WalletProfile` schema exposes `retrieved_at` and `cached` without a separate server-side staleness enum; `deriveLinkedWalletsKpi()` therefore does not invent an arbitrary staleness status.
- **CORS origin (`127.0.0.1` vs `localhost`)**: Access the local frontend via `http://localhost:3000` to match the configured backend CORS origin.
- **Frontend test runner**: Uses Node's built-in `node --test` without a React DOM testing library (`@testing-library/react` / `jsdom`).

---

## 5. Mandatory Confirmations

- **Zero fabricated operational data or fake provenance statuses introduced.**
- **No Git commit, push, or remote modification occurred.**
- **Phase 08 was not started.**
- **Existing PostgreSQL, Redis, RustFS data, and Docker volumes were preserved.**

### Recommendation on Phase 07 Closure
Both identified UI defects are resolved at their root cause with zero regressions across all frontend gates. **Phase 07 is ready for final closure and sign-off prior to beginning Phase 08.**
