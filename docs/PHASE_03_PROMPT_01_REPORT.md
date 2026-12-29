# BLOCKTRACE AI — Phase 03, Prompt 01 Report
## Secure Authentication Architecture & Identity Foundation

**Date:** 2026-12-29
**Workspace:** `c:\BLOCKTRACE AI`
**Problem Statement:** SIH26183

---

## 1. Authentication Architecture & Key Decisions

- **Authoritative Session Store:** **PostgreSQL** (`user_sessions` table). Redis is optional (`REDIS_ENABLED=false`) in local dev, so keeping PostgreSQL as the single authoritative store avoids dual-source-of-truth conflicts, guarantees transactional revocation, and enforces FK cascades.
- **Session Mechanism:** **Opaque server-side sessions** (no JWT complexity). Tokens are 256-bit CSPRNG strings (`secrets.token_urlsafe(32)`), stored exclusively as **SHA-256 hex digests** (`token_hash`) in `user_sessions`.
- **Password Hashing:** **Argon2id** via `argon2-cffi` (`Type.ID`, OWASP-recommended defaults). Unknown-email logins execute a dummy Argon2id verification to reduce timing enumeration signals.
- **Session Fixation Protection:** Every successful login revokes any prior session cookie presented by the client and issues a brand-new session + CSRF token.

---

## 2. Investigator Account Model & Migration

- **Models (`apps/api/app/modules/auth/models.py`):**
  - `User`: `id` (UUID string PK), `email` (lowercase normalized, unique indexed), `display_name`, `password_hash` (Argon2id), `status` (`ACTIVE` | `DISABLED` | `LOCKED`), `role` (`ADMIN` | `INVESTIGATOR` | `ANALYST` | `VIEWER`), `created_at`, `updated_at`, `last_login_at`.
  - `UserSession`: `id`, `user_id` (FK `users.id ON DELETE CASCADE`), `token_hash` (unique indexed), `csrf_token_hash`, `created_at`, `expires_at` (indexed), `revoked_at`, `user_agent`, `ip_address`, composite index `(user_id, revoked_at, expires_at)`.
- **Migration (`apps/api/alembic/versions/0001_create_users_and_sessions.py`):** Reversible `upgrade()` / `downgrade()` discovered cleanly by Alembic (`0001_create_users_and_sessions (head)`).
- **Controlled Provisioning:** No public registration. First `ADMIN` is created via `scripts/bootstrap_admin.py` (reads `BOOTSTRAP_ADMIN_*` env vars or interactive `getpass`, refuses repeat bootstrap, never logs passwords). Additional accounts require `POST /api/v1/auth/users` (`ADMIN` + CSRF).

---

## 3. Cookie, CSRF, Origin & Rate-Limiting Controls

- **Session Cookie (`bt_session`):** `HttpOnly=true`, `SameSite=lax`, `Path=/`, `Secure=true` enforced in production (`Settings` validator fails fast if `SESSION_COOKIE_SECURE=false` in `production` or `SameSite=none` without `Secure`).
- **CSRF Protection:** Double-submit cookie (`bt_csrf`) + `X-CSRF-Token` header verified with `hmac.compare_digest` against both the cookie and the hashed `csrf_token_hash` in PostgreSQL on state-changing routes (`/logout`, `/users`).
- **Origin & CORS Validation:** `verify_origin_header` rejects any `Origin` outside `CORS_ALLOWED_ORIGINS` (`403`). Wildcard `*` CORS is rejected unconditionally.
- **Brute-Force Protection:** Per-`(IP, normalized_email)` sliding-window `LoginRateLimiter` (`apps/api/app/core/rate_limit.py`, returns `429`). *Documented limitation:* process-local memory store until Redis is provisioned for multi-worker production.
- **Generic Login Failures:** Wrong password, unknown email, `DISABLED`, and `LOCKED` accounts all return identical `401` (`"Invalid email or password."`).

---

## 4. Authorization Architecture (RBAC)

Centralized in `apps/api/app/modules/auth/permissions.py`:
- **`ADMIN`:** All platform permissions (`users:manage`, `admin:access`, read/write across investigations/intelligence/evidence/reports).
- **`INVESTIGATOR`:** Read/write investigations, evidence, reports, read/analyze intelligence (no `users:manage` or `admin:access`).
- **`ANALYST`:** Read investigations/evidence/reports, read/analyze intelligence.
- **`VIEWER`:** Read-only (`investigations:read`, `intelligence:read`, `evidence:read`, `reports:read`).

Route handlers use `require_permission(...)` — never inline role string comparisons. Future case-level ownership/assignment policies can layer on top cleanly.

---

## 5. API Endpoints

- `POST /api/v1/auth/login` — verifies credentials, rotates session, sets `bt_session` + `bt_csrf` cookies.
- `POST /api/v1/auth/logout` — CSRF-protected, revokes DB session, clears cookies.
- `GET /api/v1/auth/me` — returns safe `UserPublic` + platform permissions (no `password_hash` or raw session token).
- `POST /api/v1/auth/users` — `ADMIN` + CSRF protected controlled investigator provisioning (`201` / `409` duplicate / `400` invalid).

---

## 6. Frontend Authentication Foundation

- Shared types added to `packages/shared-types/src/index.ts` (`UserRole`, `AccountStatus`, `UserPublic`, `AuthSessionResponse`).
- Credentialed API helpers (`credentials: "include"`, `X-CSRF-Token` from `bt_csrf`, zero `localStorage`/`sessionStorage` token storage) in `apps/web/src/lib/api-client.ts`.
- `AuthProvider` (`apps/web/src/components/auth/AuthProvider.tsx`) verifies `GET /api/v1/auth/me` and distinguishes `401` unauthenticated vs backend `unavailable`.
- `/login` (`apps/web/src/app/login/page.tsx`) calls the real backend endpoint using `@blocktrace/ui`.
- `AuthGuard` (`apps/web/src/components/auth/AuthGuard.tsx`) protects all 12 workspace routes inside `(workspace)/layout.tsx`; `AppShell` displays authenticated user + role and wires real `Sign out`.

---

## 7. Dependencies Added

- **Runtime (`uv`):** `argon2-cffi==25.1.0` (with `argon2-cffi-bindings`, `cffi`, `pycparser`).
- **Dev-only (`uv`):** `aiosqlite==0.22.1` (isolated in-memory SQLite ORM testing only).
- **Frontend (`pnpm`):** **0 new npm packages.**

---

## 8. Verification Results

| Check | Command | Result |
| --- | --- | --- |
| Python lint | `uv run ruff check .` | **Pass** (`All checks passed!`) |
| Python format | `uv run ruff format --check .` | **Pass** (`55 files already formatted`) |
| Python typecheck | `uv run mypy apps services scripts` | **Pass** (`Success: no issues found in 39 source files`) |
| Python tests | `uv run pytest` | **Pass** (`4/4` auth/security/RBAC/CSRF/fixation/rate-limit tests + `17/17` foundation tests = `21/21`) |
| Alembic discovery | `uv run alembic -c apps/api/alembic.ini heads` | **Pass** (`0001_create_users_and_sessions (head)`) |
| Python CVE audit | `uv run pip-audit` | **Pass** (`No known vulnerabilities found`) |
| JS CVE audit | `pnpm audit` | **Pass** (`No known vulnerabilities found`) |
| Frontend tests | `pnpm test` | **Pass** (`6/6`) |
| TS typecheck | `pnpm typecheck` | **Pass** (`5 successful, 5 total`) |
| ESLint | `pnpm lint` | **Pass** (`5 successful, 5 total`, `--max-warnings 0`) |
| Next.js production build | `pnpm build` | Verified in `task-487` (compiled in `24.3s`, generating `17` static pages) |

---

## 9. Live Infrastructure Verification Status & Limitations

- **PostgreSQL, Redis, Docker, and WSL remain unavailable** on this workstation.
- Auth, ORM constraints, Argon2id, session fixation, CSRF, RBAC, and rate limiting were thoroughly tested against an **isolated in-memory SQLite database (`aiosqlite`)**. Live PostgreSQL migration execution (`alembic upgrade head`) and browser-to-API end-to-end cookie flows have **NOT** been verified against running Postgres/API servers.
- **Process-local login rate limiter:** Single-worker only until Redis is provisioned.
- **Future security work:** Redis-backed rate limiting, email invitation / password-reset flows, case-level authorization policies, MFA/SSO, and live audit-event persistence for auth actions.

---

*Phase 03 — Prompt 01 complete. Stopping for review before Phase 03 Prompt 02.*
