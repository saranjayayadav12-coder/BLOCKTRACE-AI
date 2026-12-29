# BLOCKTRACE AI — Phase 04, Prompt 01 Report
## Investigation Management Foundation

**Date:** 2026-12-29
**Workspace:** `c:\BLOCKTRACE AI`
**Repository:** `https://github.com/saranjayayadav12-coder/BLOCKTRACE-AI.git`

---

## 1. Domain Architecture & Visibility Policy

Implemented the first business domain inside the existing modular monolith (`apps/api/app/modules/investigations/`), reusing the centralized RBAC matrix, PostgreSQL session infrastructure, CSRF/Origin dependencies, `@blocktrace/shared-types`, and `@blocktrace/ui`.

**Server-side visibility policy:**
- **`ADMIN` (`investigations:read_all`):** Full oversight (view all, create, edit, assign/reassign, transition, close, reopen).
- **`INVESTIGATOR`:** Can create investigations; can view, edit, transition, and close investigations they **created or are assigned to** (prevents IDOR).
- **`ANALYST` / `VIEWER`:** Read-only view of investigations **assigned to them** only.

---

## 2. Database Schema & Migration

**Migration:** `apps/api/alembic/versions/0002_create_investigations.py` (chains from `0001_create_users_and_sessions`).

- **`investigations`:** `id` (UUID string PK), `reference_id` (unique indexed `BT-YYYY-XXXXXX`), `title`, `description`, `category`, `fraud_typology`, `severity`, `priority`, `status`, `created_by_id` (FK `users.id ON DELETE RESTRICT`), `assigned_to_id` (FK `users.id ON DELETE SET NULL`), `opened_at`, `closed_at`, `closure_reason`, non-PII victim incident fields (`victim_reference`, `incident_date`, `incident_description`, `reported_loss_amount` as **`Numeric(20, 4)`**, `reported_loss_currency`, `reporting_channel`), `version` (optimistic concurrency), UTC `created_at`/`updated_at`, composite indexes on `(status, created_at)` and `(assigned_to_id, status)`.
- **`investigation_audit_events`:** Append-only application-level trail (`id`, `investigation_id` FK cascade, `actor_id` FK set null, `event_type`, `metadata_json`, UTC `created_at`). Free-text descriptions are recorded as `{"changed": true}` rather than echoed verbatim.
- **Evidence summary:** Returns `null` for `evidence_count`, `wallet_count`, and `transaction_count` honestly until those modules exist (never fabricated zeros).

---

## 3. Lifecycle State Machine

Explicitly enforced in `apps/api/app/modules/investigations/lifecycle.py` and service layer:
- `DRAFT` → `OPEN`
- `OPEN` → `UNDER_INVESTIGATION`, `ON_HOLD`, `CLOSED`
- `UNDER_INVESTIGATION` → `ON_HOLD`, `CLOSED`
- `ON_HOLD` → `UNDER_INVESTIGATION`, `CLOSED`
- `CLOSED` → *(no direct transitions; reopening requires `ADMIN` via `POST /reopen` → `UNDER_INVESTIGATION`)*
- Closed investigations reject direct metadata edits (`409 Conflict`).

---

## 4. API Endpoints (`/api/v1/investigations`)

All endpoints require authentication; all state-changing endpoints enforce CSRF + Origin validation.

- `GET /api/v1/investigations/assignable-users` (`ADMIN`)
- `POST /api/v1/investigations` (create, unique `BT-YYYY-XXXXXX`)
- `GET /api/v1/investigations` (paginated, search by ref/title, filter by status/severity/priority/assignee, allowlisted sorting + `id` tie-breaker)
- `GET /api/v1/investigations/{id}` (detail + visibility check)
- `PATCH /api/v1/investigations/{id}` (edit metadata, optimistic `version` check, closed-case guard)
- `POST /api/v1/investigations/{id}/assign` (`ADMIN`, validates target user exists & is `ACTIVE`)
- `POST /api/v1/investigations/{id}/status` (lifecycle transition)
- `POST /api/v1/investigations/{id}/close` (requires `closure_reason`, sets `closed_at`)
- `POST /api/v1/investigations/{id}/reopen` (`ADMIN`)
- `GET /api/v1/investigations/{id}/audit` (append-only audit history)

---

## 5. Frontend Workspace

- **`/investigations`:** Real backend-driven listing with search, status/severity/priority filters, sorting, pagination, and loading/empty/error states.
- **`/investigations/new`:** Real creation form with validation, decimal loss amount + currency, data-minimization warning, and redirect to `/investigations/[id]`.
- **`/investigations/[id]`:** Dynamic detail view showing persisted metadata, honest `Unavailable` evidence/wallet/transaction cards, authorized edit/assign/transition/close/reopen controls, and append-only audit history.

---

## 6. Exact Quality-Gate Results

| Gate | Command | Result |
| --- | --- | --- |
| Python lint | `uv run ruff check .` | **Pass** (`All checks passed!`) |
| Python format | `uv run ruff format --check .` | **Pass** (`65 files already formatted`) |
| Python typecheck | `uv run mypy apps services scripts` | **Pass** (`Success: no issues found in 47 source files`) |
| Python tests | `uv run pytest` | **Pass** (`24 passed, 1 warning in 8.01s`) |
| Alembic heads | `uv run alembic -c apps/api/alembic.ini heads` | **Pass** (`0002_create_investigations (head)`) |
| Python CVE audit | `uv run pip-audit` | **Pass** (`No known vulnerabilities found`) |
| JS CVE audit | `pnpm audit` | **Pass** (`No known vulnerabilities found`) |
| Frontend tests | `pnpm test` | **Pass** (`13/13` passed) |
| TS typecheck | `pnpm typecheck` | **Pass** (`5 successful, 5 total`) |
| ESLint | `pnpm lint` | **Pass** (`5 successful, 5 total`, `--max-warnings 0`) |
| Next.js production build | `pnpm build` | **Pass** (`3 successful, 3 total`; `17` static + `ƒ /investigations/[id]`) |

---

## 7. Infrastructure & Remaining Limitations

- **PostgreSQL, Redis, Docker, and WSL remain unavailable** locally. Backend tests ran against isolated in-memory SQLite (`aiosqlite`); live PostgreSQL migration execution (`alembic upgrade head`) and browser-to-API end-to-end flows remain **NOT-VERIFIED** at runtime.
- **Audit trail is append-only at application level only** (not yet cryptographically tamper-proof/WORM).
- **Wallets, transactions, tracing, evidence vault, attribution, and AI agents** are intentionally unimplemented and displayed as honest empty/unavailable states.
