# BLOCKTRACE AI — Phase 04, Prompt 02 Report
## Investigation Reliability & Integrity Hardening

**Date:** 2026-12-29
**Workspace:** `c:\BLOCKTRACE AI`
**Repository:** `https://github.com/saranjayayadav12-coder/BLOCKTRACE-AI.git`

---

## 1. Initial Audit Findings & Verified Defects Fixed

1. **Mass-assignment exposure (`apps/api/app/modules/investigations/schemas.py`):**
   - Mutating request schemas previously silently ignored unknown fields (`created_by_id`, `actor_id`, `status` on `PATCH`).
   - *Fix:* Added `model_config = ConfigDict(extra="forbid")` to `CreateInvestigationRequest`, `UpdateInvestigationRequest`, `AssignInvestigationRequest`, `ChangeStatusRequest`, `CloseInvestigationRequest`, and new `ReopenInvestigationRequest`.
2. **Non-atomic / partial optimistic locking (`service.py` & `router.py`):**
   - `version` was previously checked only in Python memory on `PATCH` metadata updates and omitted from `assign`, `status`, `close`, and `reopen`.
   - *Fix:* Added atomic compare-and-swap helper `_atomic_versioned_update()` (`UPDATE investigations SET ... WHERE id = ? AND version = ?`) across **all** mutations (`update`, `assign`, `change_status`, `close`, `reopen`), reloading with `populate_existing=True` and raising `InvestigationConflictError` (`409 Conflict`) whenever `rowcount != 1` — preventing silent overwrites and misleading audit events.
3. **Whitespace-only `closure_reason` gap (`schemas.py` & `service.py`):**
   - *Fix:* Added `@field_validator("closure_reason")` and service-layer check requiring `>= 5` non-whitespace characters.
4. **Frontend optimistic-version & conflict handling (`api-client.ts`, `investigations/[id]/page.tsx`):**
   - *Fix:* Passed `detail.version` on `assign`, `changeStatus`, `close`, and `reopen` calls, added a `Refresh` button, and appended explicit refresh guidance on `409 Conflict`.

---

## 2. Transaction Integrity & Audit Reliability

- Every mutation executes its atomic CAS `UPDATE` and `_record_event()` inside the same request transaction.
- Verified with a rollback test (`test_atomic_cas_conflict_rollback_and_extra_forbid`): simulating a failure in `_record_event()` rolls back the business update completely so no misleading audit event or partial state remains.
- Free-text descriptions remain logged as `{"changed": true}` rather than echoed verbatim into audit metadata.
- Audit storage remains append-only at the application level (not claimed as cryptographically immutable).

---

## 3. Concurrency, Lifecycle, Assignment & RBAC Verification

- **Separate-session CAS concurrency:** Tested with two independent SQLAlchemy async sessions (`s_a` commits `v1 -> v2`; `s_b` attempts stale `v1 -> 409 Conflict`).
- **Assignment integrity:** Verified `LOCKED` and inactive users cannot receive new assignments (`InvalidAssigneeError`).
- **RBAC & IDOR:** Preserved centralized policy (`ADMIN` full oversight, `INVESTIGATOR` own/assigned only, `ANALYST`/`VIEWER` read-only assigned only). Verified unauthorized cross-user access returns `403` and listing queries exclude unauthorized cases before counting/pagination.
- **No schema change needed:** Existing Alembic migrations (`0001_create_users_and_sessions`, `0002_create_investigations`) remain intact.

---

## 4. Exact Quality-Gate Results

| Gate | Command | Result |
| --- | --- | --- |
| Python lint | `uv run ruff check .` | **Pass** (`All checks passed!`) |
| Python format | `uv run ruff format --check .` | **Pass** (`66 files already formatted`) |
| Python typecheck | `uv run mypy apps services scripts` | **Pass** (`Success: no issues found in 47 source files`) |
| Python tests | `uv run pytest` | **Pass** (`25 passed, 1 warning in 8.83s`) |
| Alembic heads | `uv run alembic -c apps/api/alembic.ini heads` | **Pass** (`0002_create_investigations (head)`) |
| Python CVE audit | `uv run pip-audit` | **Pass** (`No known vulnerabilities found`) |
| JS CVE audit | `pnpm audit` | **Pass** (`No known vulnerabilities found`) |
| Frontend tests | `pnpm test` | **Pass** (`13/13` passed) |
| TS typecheck | `pnpm typecheck` | **Pass** (`5 successful, 5 total`) |
| ESLint | `pnpm lint` | **Pass** (`5 successful, 5 total`, `--max-warnings 0`) |
| Next.js production build | `pnpm build` | **Pass** (`3 successful, 3 total`; `17` static + `ƒ /investigations/[id]`) |

---

## 5. Runtime Verification & Limitations

- **PostgreSQL, Redis, Docker, and WSL remain unavailable** on this workstation.
- Separate-session concurrency, rollback, CAS updates, RBAC, and audit consistency were verified against **isolated in-memory SQLite (`aiosqlite`)**. Live PostgreSQL row-level locking/CAS concurrency, `alembic upgrade head`, and interactive browser-to-API workflows remain **NOT-VERIFIED** at runtime.
