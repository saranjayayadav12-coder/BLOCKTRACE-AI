# BLOCKTRACE AI — Pre-Phase 07 Engineering, Security & Reliability Audit

**Date:** 2026-12-31  
**Scope:** Complete repository audit covering Phases 01–06 (Foundation, Design System & Shell, Auth & RBAC, Investigation Management, Victim Intelligence Intake, Evidence Storage & Integrity, Infrastructure & RustFS, and Multi-Chain Blockchain Provider Integration).  
**Git Status:** Uncommitted local changes only (no commits, no pushes, no remote modifications).  
**Phase Gate:** Phase 07 has **not** been started.

---

## 1. Audit Scope & Release-Gate Decision

**Decision: READY FOR PHASE 07 (DEVELOPMENT BASELINE) — NOT YET PRODUCTION-CERTIFIED.**

All locally fixable defects identified during Stages 1–10 have been resolved and independently verified. Zero critical or high-severity security defects remain in the codebase or dependency trees. Production deployment still requires external operational controls documented honestly in Section 9 (TLS termination, secrets manager, WORM/legal-hold storage, dedicated Esplora/RPC tiers, automated off-host backups, and monitoring/alerting).

---

## 2. Baseline Inventory (Phases 01–06)

| Phase | Domain | Verification Status |
| --- | --- | --- |
| Phase 01 | Monorepo, FastAPI, Next.js 15, async PostgreSQL, Redis, RustFS 1.1.0 | **VERIFIED** |
| Phase 02 | Design system (`@blocktrace/ui`), AppShell, 12 workspace routes, `favicon.ico` (`200`) | **VERIFIED** |
| Phase 03 | Argon2id, opaque PG sessions, CSRF double-submit, Origin check, RBAC, fail-closed prod rate limiter | **VERIFIED** |
| Phase 04 | Investigation CRUD, lifecycle state machine, optimistic locking, append-only audit events | **VERIFIED** |
| Phase 05 | Victim intake, EIP-55/Base58Check/Bech32 validation, streaming 10 MiB evidence upload, SHA-256 verification, RustFS storage | **VERIFIED** |
| Phase 06 | Blockstream Esplora (Bitcoin) + Alchemy JSON-RPC (Ethereum, Polygon, BSC, Arbitrum), Explorer UI | **VERIFIED (5/5 LIVE)** |

---

## 3. Discovered Issues, Severity & Remediations

| # | Issue | Severity | Root Cause | Remediation | Status |
| --- | --- | --- | --- | --- | --- |
| 1 | PostgreSQL session commit race on auth | **High** | `login()` returned `Set-Cookie` before FastAPI's `yield`-dependency `get_db_session()` committed the new session row, causing rapid follow-up requests to hit `401`. | Added explicit `await db.commit()` in `auth/router.py` (`login`, `logout`, `provision_user`). Verified with 10/10 rapid cycles. | **FIXED** |
| 2 | Potential PostgreSQL commit race on Investigations mutations | **Medium** | `investigations/router.py` relied on `yield`-dependency commit after returning `200`/`201`. | Added explicit `await db.commit()` before returning on `create`, `update`, `assign`, `change_status`, `close`, and `reopen`. | **FIXED** |
| 3 | Unsanitized `Content-Disposition` filename & missing `Cache-Control: no-store` on evidence download | **Medium** | `intake/router.py` interpolated `original_filename` directly into response header without defensive CR/LF/quote stripping or cache restriction. | Stripped `"`, `\`, `\r`, `\n` with fallback `"evidence"` and added `Cache-Control: no-store`. | **FIXED** |
| 4 | Missing baseline HTTP security headers | **Low** | `main.py` omitted `Referrer-Policy` and `Permissions-Policy`. | Added `Referrer-Policy: strict-origin-when-cross-origin` and `Permissions-Policy: camera=(), microphone=(), geolocation=()`. | **FIXED** |
| 5 | Stale OpenAPI description | **Low** | `main.py` still read `"Domain modules are not implemented yet."` | Updated to accurately describe Phases 01–06 modules. | **FIXED** |
| 6 | Redis rate-limit key leakage across repeated pytest runs | **Low** | `test_auth.py` called `reset_all()` (in-memory only), leaving live Redis keys for 300s. | Cleared `testclient:brute@agency.example` via `await login_rate_limiter.clear_async(...)` before and after test. | **FIXED** |
| 7 | Production fail-closed gap on uninitialized Redis client | **High** | `rate_limit.py` fell back to in-memory limiting in `production` when `REDIS_ENABLED=true` but client was uninitialized. | Fixed earlier in audit to raise `RateLimitUnavailableError` (`503`) in production. | **FIXED** |
| 8 | Hardcoded `UNAVAILABLE` badge on `/login` & outdated sidebar copy | **Low** | `login/page.tsx` used static `<ProvenanceBadge status="UNAVAILABLE" />`; `AppShell.tsx` displayed Phase 02 placeholder copy. | Wired live HTTP-status-only `/ready` check (zero internal info leaked) and accurate sidebar copy. | **FIXED** |

---

## 4. Files Changed During This Audit

- [main.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/main.py) (security headers + accurate OpenAPI description)
- [router.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intake/router.py) (`Content-Disposition` sanitization + `Cache-Control: no-store`)
- [router.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/investigations/router.py) (explicit `await db.commit()` across all 6 write endpoints)
- Plus prior uncommitted Phase 06 & remediation files (no Git commits/pushes).

---

## 5. Verification Evidence (Stage 10 Full Regression)

| Gate | Command | Result |
| --- | --- | --- |
| Ruff check | `uv run ruff check .` | **PASS** (`All checks passed!`) |
| Ruff format | `uv run ruff format --check .` | **PASS** (`92 files already formatted`) |
| Mypy | `uv run mypy apps services scripts` | **PASS** (`0 issues in 65 source files`) |
| Full Pytest (`RUN_LIVE_INTEGRATION=1`) | `uv run pytest -v` | **PASS** (`44 passed, 0 failed, 0 skipped, 1 warning in 18.88s`) |
| Python dependency audit | `uv run pip-audit` | **PASS** (`No known vulnerabilities found`) |
| Node dependency audit | `pnpm audit` | **PASS** (`No known vulnerabilities found`) |
| Frontend tests | `pnpm test` | **PASS** (`13/13 passed`) |
| TypeScript typecheck | `pnpm typecheck` | **PASS** (`5/5 tasks`) |
| ESLint | `pnpm lint` | **PASS** (`5/5 tasks`, `--max-warnings 0`) |
| Next.js production build | `pnpm build` | **PASS** (`18/18` static pages) |
| Docker Compose health | `postgres`, `redis`, `rustfs` | **PASS** (all `Up (healthy)`, loopback-only) |
| Alembic head | `uv run alembic current` | **PASS** (`0003_create_victim_intake (head)`) |
| Isolated PG backup & restore | `pg_dump` → `psql` into separate table | **PASS** (`694` bytes, row verified & cleaned up) |
| Isolated RustFS backup & restore | export bytes + SHA-256 → restore key | **PASS** (`65` bytes, SHA-256 match & cleaned up) |
| Live Playwright `setInputFiles` E2E | Prior run (Chromium `161.0.8219.4`) | **PASS** (upload, dup `409`, invalid `400`, reuse, download, reload, viewer `403`, cleanup) |
| Live Blockchain Providers | Bitcoin + ETH (`1`) + Polygon (`137`) + BSC (`56`) + Arbitrum (`42161`) | **PASS (5/5 LIVE)** |

---

## 6. Security Assessment

- **Authentication & Sessions:** Argon2id password hashing, opaque SHA-256 hashed session tokens in PostgreSQL, HTTP-only cookies, `SameSite` enforcement, CSRF double-submit + `Origin` validation, explicit commit before `Set-Cookie`.
- **Authorization:** Centralized `Permission` matrix enforced server-side on every protected endpoint; object-level investigation ownership checks verified (`403` for unauthorized `VIEWER`).
- **Evidence & Upload Security:** Streaming 64 KiB chunked 10 MiB cap (`413`), magic-byte/MIME validation, SHA-256 computed on raw bytes and re-verified on download (`503` on tamper), safe UUID object keys, sanitized `Content-Disposition`, `Cache-Control: no-store`, `nosniff`, private-by-default RustFS bucket (`403` anonymous GET).
- **SSRF & Secret Safety:** Provider URLs enforce `https://` and reject private/loopback/link-local/metadata IPs; `follow_redirects=False`; `ALCHEMY_API_KEY` never logged or leaked; `.env` verified git-ignored.
- **Dependencies:** `0` known vulnerabilities in both Python (`pip-audit`) and Node (`pnpm audit`).

---

## 7. Known Limitations & Production-Readiness Blockers (Honest Classification)

1. **`StarletteDeprecationWarning` (`starlette/testclient.py:41`):** Upstream deprecation (`httpx` → `httpx2`) in `starlette 1.11.2`. Not a runtime defect; intentionally not suppressed.
2. **Audit-log tamper resistance:** Application-level append-only tables (`investigation_audit_events`, `intake_processing_events`) are **not** cryptographically chained (hash-chained Merkle/WORM) and **not** immune to a superuser modifying PostgreSQL directly.
3. **Evidence immutability:** RustFS local setup enforces private access and SHA-256 integrity verification, but does **not** yet implement S3 Object Lock / WORM retention or legal hold.
4. **Public Blockstream Esplora tier:** Subject to strict rate limits (`HTTP 429`). Retry recovery and exhaustion are verified; sustained production requires self-hosted Esplora or an enterprise SLA.
5. **Windows `psycopg3` async event loop:** `uvicorn` on Python 3.12 Windows requires a `SelectorEventLoop` (Linux/Docker uses it natively).
6. **Production infrastructure requirements (not yet provisioned):** TLS termination, external secrets manager (Vault/KMS), automated off-host backup scheduling, storage redundancy, centralized metrics/alerting, and formal penetration testing.
