# BLOCKTRACE AI — Infrastructure Reliability, Persistence & Runtime Verification Report

**Date:** 2026-12-30  
**Scope:** Final infrastructure reliability and persistence audit covering PostgreSQL 16.8, Redis 7.4.2, RustFS 1.1.0, evidence integrity, rate-limiter fail-closed enforcement, test isolation, container restart recovery, and Docker health checks.  
**Git Status:** Uncommitted local changes only (no commit, no push, no remote modifications).  
**Phase Gate:** Phase 06 has **not** been started.

> **Important disclaimer:** Passing local Docker Compose infrastructure checks does **not** constitute production readiness. Production deployment additionally requires TLS termination, secrets management, automated backups, monitoring/alerting, WORM/legal-hold storage policies, and Linux/container runtime testing.

---

## Summary Status Matrix

| Audit Area | Status | Notes |
| --- | --- | --- |
| 1. PostgreSQL persistence across restart | **VERIFIED** | Isolated scratch table row survived `docker restart` unchanged; `alembic_version` remained `0003_create_victim_intake`. |
| 2. Redis distributed behavior & failure handling | **VERIFIED** | Two independent clients shared rate-limit state; production fails closed (`RateLimitUnavailableError` → HTTP `503`) on both Redis error and uninitialized client; stale-socket reconnect verified after restart; `health_check_interval=30` added. |
| 3. Evidence integrity | **VERIFIED** | SHA-256 computed from raw uploaded bytes, persisted, re-hashed on download, mismatch raises `IntakeStorageUnavailableError` (`503`); S3 ETag never treated as SHA-256. |
| 4. RustFS persistence & security | **VERIFIED** | Object survived `docker restart` byte-for-byte with identical SHA-256; metadata readable; anonymous GET returned `403` before & after restart; invalid credentials rejected; isolated object deleted and confirmed gone. |
| 5. Test isolation | **VERIFIED** | Unique UUID keys under `integration-tests/` and `persistence-audit/`; cleanup in `finally`; scratch DB table dropped after verification; no real investigations/evidence touched; no secrets printed; gated by `RUN_LIVE_INTEGRATION=1` (skips explicitly rather than faking a pass). |
| 6. Container restart recovery | **VERIFIED** | RustFS, PostgreSQL, and Redis each restarted individually without deleting named volumes; all returned `healthy`. |
| 7. RustFS health-check verification | **VERIFIED** | Upgraded Docker health check from `/health/live` (process liveness only) to `/health/ready` (verifies `iam`, `lock`, `poolMetadata`, `degradedReasons: []`). |
| 8. End-to-end live browser flows (UI + API) | **NOT VERIFIED** | Not re-executed through a running browser + `uvicorn` + `next start` stack in this pass. |

---

## 1. PostgreSQL Persistence — **VERIFIED**

- **Image:** `postgres:16.8-alpine3.21` (named volume `postgres_data:/var/lib/postgresql/data`, loopback binding `127.0.0.1:5432:5432`).
- **Alembic migration head:** `0003_create_victim_intake` (full chain `0001_create_users_and_sessions` → `0002_create_investigations` → `0003_create_victim_intake`).
- **Live persistence test (isolated scratch table, zero modifications to real tables):**
  1. Created `public._persistence_audit_tmp`, inserted UUID-tagged row, committed.
  2. Ran `docker restart blocktrace-ai-local-postgres-1` (no volume deletion).
  3. Waited until container health status reported `healthy`.
  4. Reconnected via async SQLAlchemy (`postgresql+psycopg://`, `WindowsSelectorEventLoopPolicy` on `win32`).
  5. Verified committed row returned `persisted` and `alembic_version` remained `0003_create_victim_intake`.
  6. Dropped `public._persistence_audit_tmp`.

Sanitized output:
```text
RESTARTING blocktrace-ai-local-postgres-1...
RECOVERED blocktrace-ai-local-postgres-1 status=healthy
POSTGRES_PERSISTENCE=VERIFIED row=persisted alembic_head=0003_create_victim_intake
```

---

## 2. Redis Distributed Behavior & Failure Handling — **VERIFIED**

- **Image:** `redis:7.4.2-alpine3.21` (named volume `redis_data:/data`, `--appendonly yes`, loopback binding `127.0.0.1:6379:6379`).
- **Files audited & hardened:** [rate_limit.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/core/rate_limit.py), [redis.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/core/redis.py), [router.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/auth/router.py).
- **Defects identified & fixed during this audit:**
  1. When `REDIS_ENABLED=true` and `redis_manager.is_initialized` was `False`, `is_limited_async` / `record_failure_async` previously fell through to in-memory limiting even in `production`. Fixed so `production` **always fails closed** with `RateLimitUnavailableError` (mapped to HTTP `503` in auth router).
  2. Updated docstring in [rate_limit.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/core/rate_limit.py) to explicitly distinguish `production` (fail closed) from non-production fallback (logs warning, does not claim distributed enforcement).
  3. Added `health_check_interval=30` to `aioredis.from_url(...)` in [redis.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/core/redis.py) to detect dead pooled TCP sockets.
- **Shared distributed state verified live:** Recorded 2 failures on independent client/worker A; independent client/worker B immediately observed `is_limited_async == True`.
- **Restart & stale-socket recovery verified live:**
  - After `docker restart blocktrace-ai-local-redis-1`, the **first** call on an already-open pool returned `ConnectionError` (expected stale socket drop), and the **second** call automatically reconnected and returned `True Redis connection verified.`.
  - Unit tests in [test_auth.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_auth.py) verify production fail-closed behavior for both `RedisConnectionError` and uninitialized client.

Sanitized output:
```text
REDIS_SHARED_STATE=VERIFIED limited_on_worker_b=True
BEFORE_RESTART: True Redis connection verified.
AFTER_RESTART_CALL_1: False Redis connection failed (ConnectionError).
AFTER_RESTART_CALL_2: True Redis connection verified.
```

---

## 3. Evidence Integrity — **VERIFIED**

- **Files audited:** [service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intake/service.py), [router.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intake/router.py), [storage.py](file:///c:/BLOCKTRACE%20AI/services/evidence/storage.py).
- **Verified invariants:**
  1. Upload streams in bounded 64 KiB chunks with `MAX_EVIDENCE_BYTES_DEFAULT` cap (returns HTTP `413`).
  2. SHA-256 is calculated from the raw uploaded bytes (`hashlib.sha256(data).hexdigest()`), persisted in `IntakeEvidenceAttachment.sha256_digest`, and deduplicated per intake (`409`).
  3. Download re-hashes retrieved bytes (`hashlib.sha256(content).hexdigest()`) and compares with the persisted digest. Any mismatch logs `evidence_integrity_mismatch` and raises `IntakeStorageUnavailableError` (HTTP `503`); corrupted bytes are never returned or marked verified.
  4. DB failure after S3 upload triggers best-effort compensating `delete_object(object_key)`.
  5. S3 `ETag` is returned solely as `ObjectMetadata.etag` and is **never** compared to or treated as a SHA-256 digest (confirmed live: `etag_is_sha256=False`).
- **Automated coverage:** [test_intake.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_intake.py) verifies SHA-256 digest length/value vs MD5, duplicate upload rejection (`409`), tampered-byte detection on download (`IntakeStorageUnavailableError`), storage-unavailable handling (`503`), and compensating `delete_object` cleanup.

---

## 4. RustFS Persistence & Security — **VERIFIED**

- **Image:** `rustfs/rustfs@sha256:2b7ab5b97481d4670de29826b09999ec809ad94e1825cec39642023477742620` (`v1.1.0`, `linux/amd64`, runtime user `rustfs`, `Apache-2.0`).
- **Compose config:** [docker-compose.yml](file:///c:/BLOCKTRACE%20AI/infrastructure/docker/docker-compose.yml) (loopback-only `127.0.0.1:9000-9001`, named volume `rustfs_data:/data`, Boto3 path-style addressing, ACL-independent private-by-default operations).
- **Live persistence & security results:**
  - Uploaded isolated 61-byte object under `persistence-audit/<uuid>.txt`.
  - Anonymous unauthenticated HTTP GET returned `403` before restart and `403` after restart.
  - Restarted container (`docker restart blocktrace-ai-local-rustfs-1`, no volume deletion) and waited for `healthy` via `/health/ready`.
  - Metadata retrieved (`size_bytes=61`), downloaded byte-for-byte, SHA-256 matched exactly, `etag_is_sha256=False`.
  - Invalid credentials raised `StorageError` (`error_code=403`).
  - Deleted isolated object and verified `object_exists(key) == False`.

Sanitized output:
```text
WAIT_RUSTFS: healthy
RUSTFS_ANON_BEFORE_RESTART=403
RESTARTING blocktrace-ai-local-rustfs-1...
RECOVERED blocktrace-ai-local-rustfs-1 status=healthy
RUSTFS_ANON_AFTER_RESTART=403
RUSTFS_PERSISTENCE=VERIFIED bytes=61 sha256_match=True etag_is_sha256=False
RUSTFS_INVALID_CREDS_REJECTED=VERIFIED
RUSTFS_CLEANUP_VERIFIED exists_after_delete=False
```

---

## 5. Health-Check Verification — **VERIFIED**

Probed RustFS 1.1.0 live endpoints directly:
- `GET /health` → `200` (`{"service":"rustfs-endpoint","status":"ok","version":"1.1.0"}`)
- `GET /health/live` → `200` (process liveness only)
- `GET /health/ready` → `200` (`{"degradedReasons":[],"details":{"iam":{"ready":true,"status":"connected"},"lock":{"ready":true,"status":"connected"},"poolMetadata":{"ready":true,"status":"writable"}}}`)

Updated [docker-compose.yml](file:///c:/BLOCKTRACE%20AI/infrastructure/docker/docker-compose.yml) to use:
```yaml
test: ["CMD", "curl", "-f", "http://127.0.0.1:9000/health/ready"]
```
so Docker reports actual storage readiness rather than process liveness.

---

## 6. Test Isolation — **VERIFIED**

Inspected [test_live_infrastructure.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_infrastructure.py):
- Explicitly skipped unless `RUN_LIVE_INTEGRATION=1` is set (never silently fakes a pass when containers are stopped).
- All S3 objects use unique UUID keys under `integration-tests/` and are cleaned up in `finally` blocks only for the key created by that test.
- All Redis rate-limit keys use unique UUID suffixes under `integration:` and are cleared in `finally` blocks.
- Live PostgreSQL persistence test used an isolated temporary table (`public._persistence_audit_tmp`) dropped immediately after verification; no real investigations, users, or victim submissions were touched.
- Zero credentials or secret values are printed by tests or logs.

---

## 7. Container Restart Recovery — **VERIFIED**

Each container was restarted individually using `docker restart` (never `docker compose down -v`):
- `blocktrace-ai-local-rustfs-1` → recovered `healthy` (`/health/ready`), volume preserved.
- `blocktrace-ai-local-postgres-1` → recovered `healthy` (`pg_isready`), volume preserved.
- `blocktrace-ai-local-redis-1` → recovered `healthy` (`redis-cli ping`), volume preserved.
- Live FastAPI `/health` (`200 ok`) and `/ready` (`200 ready` with `postgresql: ok`, `redis: ok`, `object_storage: ok`) passed in `tests/integration/test_live_infrastructure.py`.

---

## 8. Final Quality & Security Gates

| Gate | Command | Result |
| --- | --- | --- |
| Ruff lint | `uv run ruff check .` | **PASS** (`All checks passed!`) |
| Ruff format | `uv run ruff format --check .` | **PASS** (`81 files already formatted`) |
| Mypy | `uv run mypy apps services scripts` | **PASS** (`Success: no issues found in 56 source files`) |
| Pytest (unit + live integration) | `$env:RUN_LIVE_INTEGRATION="1"; uv run pytest -v` | **PASS** (`36 passed, 1 warning in 9.56s`) |
| Python dependency audit | `uv run pip-audit` | **PASS** (`No known vulnerabilities found`) |
| Frontend tests | `pnpm test` | **PASS** (`13/13 passed`, 3 suites) |
| TypeScript typecheck | `pnpm typecheck` | **PASS** (`5/5 tasks`) |
| ESLint | `pnpm lint` | **PASS** (`5/5 tasks`, `--max-warnings 0`) |
| Next.js production build | `pnpm build` | **PASS** (`17/17` static pages) |
| Node dependency audit | `pnpm audit` | **PASS** (`No known vulnerabilities found`) |

---

## 9. Live Stack E2E Verification & Warning Investigation (2026-12-30)

### Versions Tested
- **FastAPI:** `0.170.3`
- **Starlette:** `1.11.2`
- **httpx:** `0.29.0`
- **Next.js:** `15.5.31` (served via `pnpm --filter @blocktrace/web start -- -p 3000`, `/login` returned HTTP `200`)
- **Backend launcher note (Windows):** `uvicorn.run(..., loop='asyncio')` on Python 3.12 Windows constructs `ProactorEventLoop`, causing `psycopg` async `InterfaceError` on `/ready` (`503`). Launching `uvicorn.Server` with `asyncio.run(..., loop_factory=lambda: asyncio.SelectorEventLoop(selectors.SelectSelector()))` resolved this and `/ready` returned HTTP `200` (`postgresql`, `redis`, `object_storage` all `"ok"`).

### Interactive Chrome Browser E2E — **8/9 PASS (Step 7 MCP-root restricted)**
Executed via live Google Chrome connected over Chrome DevTools MCP against the real Next.js frontend (`http://localhost:3000`) and FastAPI backend (`http://127.0.0.1:8000`, `/ready` → `200` with PostgreSQL 16.8, Redis 7.4.2, and RustFS 1.1.0). Zero mocked responses; zero passwords, cookies, or session tokens printed.

| # | Step | Result | Observed Details |
| --- | --- | --- | --- |
| 1 | Unauthenticated redirect | **PASS** | `/dashboard` redirected to `/login?next=%2Fdashboard` (`/auth/me` returned `401`). |
| 2 | Invalid login | **PASS** | Remained on `/login`; alert shown: `Sign in failed — Invalid email or password.` |
| 3 | Valid Admin login | **PASS** | Redirected to `/dashboard`; displayed `E2E Admin` / `ADMIN`. |
| 4 | Session persistence & protected routes | **PASS** | Visited `/investigations`, `/admin`, and hard-reloaded `/admin`; remained signed in. |
| 5 | Create & update investigation | **PASS** | Created `BT-2026-C19108` (`150d0a64-b100-492f-86a6-5f026fb1546f`), updated title to `E2E Browser Verification Case - Updated`, reloaded, confirmed persisted from PostgreSQL with `UPDATED` and `CREATED` audit entries. |
| 6 | Victim intake workflow | **PASS** | Created draft `INT-2026-4D9A9D` (`03c84027-37f0-4ec4-8c42-e6c720bfd3ed`). Invalid ETH `0xINVALID` → `FORMAT_INVALID`. Valid EIP-55 ETH and BTC Bech32 → `FORMAT_VALID`. Duplicate ETH → HTTP `409` error shown in UI. Submitted `DRAFT` → `SUBMITTED` (`Version v2`). |
| 7 | Evidence upload & download via file dialog | **BLOCKED (MCP tool restriction)** | `mcp_chrome_devtools_upload_file` returned `Access denied: path ... is not within any of the configured workspace roots.` Upload UI rendered properly (`Choose file` + disabled `Upload Evidence`). RustFS upload/metadata/SHA-256/byte-for-byte download/403/409/503 round-trip is **VERIFIED** in the live HTTP E2E table below. |
| 8 | Logout & session invalidation | **PASS** | Clicked `Sign out` → redirected to `/login`; revisiting `/dashboard` returned `401` on `/auth/me` and bounced back to `/login`. |
| 9 | Viewer role restrictions | **PASS** | Clean isolated context (`E2E Viewer` / `VIEWER`). `/admin` rendered `403 — Access restricted`. Admin case `/investigations/150d0a64-b100-492f-86a6-5f026fb1546f` returned HTTP `403` on detail & audit endpoints; UI displayed `You do not have access to this investigation.`. Logged out cleanly. |

**Minor UI/console observations discovered during Chrome QA (non-blocking):**
- `GET /favicon.ico` returned `404` twice on initial load.
- Login page displays an `UNAVAILABLE` badge above `Investigator Sign In` even when backend is live.
- Sidebar footer still reads `PHASE 02 — APP SHELL / Modules not yet connected`.
- No hydration warnings or uncaught JavaScript errors occurred.

**Cleanup verified:** Removed `.e2e-evidence.png` fixture, deleted isolated test records (`150d0a64-b100-492f-86a6-5f026fb1546f`, `03c84027-37f0-4ec4-8c42-e6c720bfd3ed`) and E2E test users/sessions (`users=0`, `user_sessions=0`, `investigations=0`, `victim_intake_submissions=0`, `intake_evidence_attachments=0`), and stopped temporary `uvicorn` and `next start` servers.

**Session recordings (conversation artifacts):** `recording.mp4`, `recording_2.mp4`, `recording_3.mp4`, `recording_4.mp4` under browser subagent `5de6573c-b8c2-4a48-bed1-04bcbe8b6862`.

### Live HTTP-to-Backend E2E (Real PostgreSQL + Redis + RustFS + Uvicorn) — **VERIFIED**
All 21 isolated checks passed against the real running stack using ephemeral test accounts (`e2e-admin@blocktrace.local`, `e2e-viewer@blocktrace.local`; zero passwords, cookies, or session tokens logged):

| Category | Check | Result |
| --- | --- | --- |
| Auth | Invalid login rejected (`401`) | **PASS** |
| Auth | Valid admin login (`200`, `bt_session` + `bt_csrf` cookies set) | **PASS** |
| Auth | `GET /api/v1/auth/me` (`200`, role `ADMIN`, no `password_hash`) | **PASS** |
| Security | Missing CSRF token rejected (`403`) | **PASS** |
| Security | Untrusted `Origin` header rejected (`403`) | **PASS** |
| Auth | Logout invalidates session (`GET /me` → `401`) | **PASS** |
| Auth | Expired DB session rejected (`GET /me` → `401`) | **PASS** |
| Investigations | Create (`201`) & update (`200`, version incremented) | **PASS** |
| Investigations | Stale optimistic-lock version rejected (`409`) | **PASS** |
| Victim Intake | Invalid EVM address `0xINVALID` saved as `FORMAT_INVALID` | **PASS** |
| Victim Intake | Valid EIP-55 EVM address saved as `FORMAT_VALID` | **PASS** |
| Victim Intake | Duplicate EVM address rejected (`409`) | **PASS** |
| Victim Intake | Valid Bitcoin Bech32 address saved as `FORMAT_VALID` | **PASS** |
| Victim Intake | Submit transitions `DRAFT` → `SUBMITTED` | **PASS** |
| Victim Intake | Editing non-draft submitted intake rejected (`409`) | **PASS** |
| Evidence | Real PNG upload to live RustFS (`201`, SHA-256 matched raw bytes) | **PASS** |
| Evidence | Duplicate evidence upload rejected (`409`) | **PASS** |
| Evidence | Persisted PostgreSQL metadata verified (`size_bytes`, `sha256_digest`) | **PASS** |
| Evidence | Download byte-for-byte + `X-Evidence-SHA256` + `nosniff` (`200`) | **PASS** |
| Evidence | Viewer role blocked from downloading evidence (`403`) | **PASS** |
| Evidence | Corrupted RustFS object detected on download (`503`, never served) | **PASS** |

**Cleanup verified:** Isolated S3 object deleted from RustFS; all E2E DB records and users deleted, returning all 5 tables (`users`, `user_sessions`, `investigations`, `victim_intake_submissions`, `intake_evidence_attachments`) to count `0`. Temporary `uvicorn` and `next start` servers were terminated cleanly.

### Python Test Warning Investigation
- **Warning:** `StarletteDeprecationWarning: Using httpx with starlette.testclient is deprecated; install httpx2 instead.`
- **Exact source:** `starlette/testclient.py:41` (`starlette 1.11.2`, `fastapi 0.170.3`, `httpx 0.29.0`).
- **Assessment:** Upstream deprecation warning only (not a runtime defect in BLOCKTRACE AI). Resolved cleanly in the live integration suite by using `httpx.AsyncClient(ASGITransport)`. Remaining unit tests continue to use `TestClient` until `httpx2` is intentionally adopted; warning is intentionally **not** suppressed.

---

## 10. Foundation UI Remediation After Interactive Chrome E2E (2026-12-30)

Three application-level UI defects identified during interactive Chrome QA were resolved without modifying backend security controls or introducing fake statuses:

1. **Login Page Availability Badge** ([login/page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/login/page.tsx), [api-client.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/api-client.ts)):
   - **Root cause:** Line 66 rendered a hardcoded `<ProvenanceBadge status="UNAVAILABLE" />` regardless of actual backend health.
   - **Fix:** Added `fetchApiAvailability(signal)` in `api-client.ts` probing `GET /ready` with `cache: "no-store"` and mapping **HTTP status only** (`200` → `API Ready`, `503` → `API Degraded`, network/other error → `API Unavailable`, initial → `Checking API…`). Zero internal dependency names or error details are exposed on the unauthenticated login screen.
2. **Sidebar Status Copy** ([AppShell.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/components/shell/AppShell.tsx)):
   - **Root cause:** Outdated footer text read `Phase 02 — App Shell / Modules not yet connected`.
   - **Fix:** Updated to `Auth · Cases · Intake` / `Blockchain tracing pending` to accurately reflect implemented vs pending capabilities.
3. **Favicon HTTP 404** (`apps/web/src/app/favicon.ico`):
   - **Root cause:** No `favicon.ico` existed in Next.js App Router, causing `GET /favicon.ico` → `404`.
   - **Fix:** Generated a valid `32×32` PNG-in-ICO `apps/web/src/app/favicon.ico` (175 bytes) matching the BLOCKTRACE AI obsidian/cyan palette.
   - **Verified live** on `next start`: `FAVICON_HTTP=200 SIZE=175 TYPE=image/x-icon`, `LOGIN_HTTP=200`.
4. **Frontend Evidence Upload & Download UI** ([intake/page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/intake/page.tsx), [api-client.ts](file:///c:/BLOCKTRACE%20AI/apps/web/src/lib/api-client.ts)):
   - Verified `uploadIntakeEvidence()` builds `FormData`, sends `credentials: "include"`, attaches `X-CSRF-Token` from `bt_csrf` cookie, omits manual `Content-Type` (so browser sets multipart boundary), and surfaces backend `detail` errors via `ApiRequestError`.
   - Added `getEvidenceDownloadUrl(intakeId, attachmentId)`, rendered file size (`bytes`) + full SHA-256 digest + authenticated `Download` link on each attachment card, and reset the `<input type="file">` element via `useRef` after upload.
   - **Browser file-dialog upload status:** **STILL BLOCKED (MCP workspace-root restriction)** — `mcp_chrome_devtools_upload_file` denies local file paths outside its configured workspace roots. Live RustFS upload/metadata/SHA-256/byte-for-byte download/403/409/503 remains **VERIFIED** via the prior live HTTP E2E pass.

### Regression Quality Gates (After UI Remediation)
- **Python:** `uv run ruff check .` (**PASS**), `uv run ruff format --check .` (**PASS**, 81 files), `uv run mypy apps services scripts` (**PASS**, 56 files), `uv run pytest -v` (**33 passed, 3 skipped [live integration], 1 warning** — Docker Desktop was stopped after server restart, so live container tests were explicitly skipped, not faked).
- **Frontend:** `pnpm test` (**13/13 passed**), `pnpm typecheck` (**5/5**), `pnpm lint` (**5/5**, `--max-warnings 0`), `pnpm build` (**18/18** static pages including `/favicon.ico`).
- **Live Next.js server check:** `GET /favicon.ico` → `200` (`175` bytes, `image/x-icon`); `GET /login` → `200`.
- **Cleanup:** Temporary `next start` server stopped; no temporary test accounts, records, or fixture files left behind.

---

## 11. Final Live Infrastructure & Integration Verification (Phases 01–05, 2026-12-30)

Executed against live Docker Engine services (`postgres:16.8-alpine3.21`, `redis:7.4.2-alpine3.21`, `rustfs/rustfs@sha256:2b7ab5b97481d4670de29826b09999ec809ad94e1825cec39642023477742620`), all **Up (healthy)** with loopback-only bindings (`127.0.0.1:5432`, `6379`, `9000-9001`).

### Two Real Defects Caught & Fixed During Live Verification
1. **PostgreSQL Session Commit Race Condition** ([router.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/auth/router.py)):
   - **Defect:** `login()` returned `Set-Cookie` headers before FastAPI's `yield`-dependency `get_db_session()` committed the new `user_sessions` row. Under live PostgreSQL, rapid follow-up requests received `401 Unauthorized` right after `200 OK` login.
   - **Fix:** Added explicit `await db.commit()` before returning in `login()`, `logout()`, and `provision_user()`.
   - **Verified:** 10/10 rapid sequential `login → /me → logout → /me (401)` cycles passed against live PostgreSQL.
2. **Non-Deterministic Redis Rate-Limit Key Leak Between Test Runs** ([test_auth.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_auth.py)):
   - **Defect:** Running `pytest` twice within 300 seconds hit the persisted Redis key `bt:ratelimit:login:testclient:brute@agency.example` because `reset_all()` only cleared in-memory state.
   - **Fix:** Added `await login_rate_limiter.clear_async("testclient:brute@agency.example")` before and after the brute-force assertion in `test_full_auth_session_csrf_fixation_and_rbac_flow`.

### Results Summary

| Check | Status | Details |
| --- | --- | --- |
| Docker Compose health (`postgres`, `redis`, `rustfs`) | **PASS** | All 3 containers `Up (healthy)`, no volumes deleted. |
| Alembic migration head | **PASS** | `0003_create_victim_intake (head)`. |
| Live integration tests (`RUN_LIVE_INTEGRATION=1`) | **PASS** | **3/3 passed, 0 skipped** (RustFS lifecycle/privacy/SHA-256/bad creds, Redis PING + distributed rate limit, FastAPI `/health` + `/ready`). |
| Full backend pytest (`RUN_LIVE_INTEGRATION=1`) | **PASS** | **36 passed, 0 skipped, 1 warning** (`11.09s`, upstream `StarletteDeprecationWarning`). |
| Ruff check / format / Mypy | **PASS** | `All checks passed!`, `81 files already formatted`, `0 issues in 56 source files`. |
| Live backend endpoints | **PASS** | `GET /health` → `200`, `GET /ready` → `200` (CORS `Access-Control-Allow-Origin: http://localhost:3000` verified; all 3 dependencies `"ok"`). |
| Frontend tests / typecheck / lint / build | **PASS** | `test` `13/13`, `typecheck` `5/5`, `lint` `5/5` (`--max-warnings 0`), `build` `18/18` static pages. |
| Live frontend endpoints | **PASS** | `GET /login` → `200`, `GET /favicon.ico` → `200` (`175` bytes, `image/x-icon`). |
| Live HTTP evidence workflow (RustFS + PG) | **PASS** | Upload (`201`, SHA-256 match), duplicate (`409`), DB metadata verified, download (`200`, byte-for-byte + `X-Evidence-SHA256`), viewer blocked (`403`), corrupted object rejected (`503`). |
| Cleanup & data preservation | **PASS** | Isolated S3 object deleted (`object_exists == False`); all 5 DB tables returned to exact pre-test count `0`. |
| Interactive browser evidence upload (`setInputFiles`) | **PASS** | Verified via isolated temporary Playwright `1.66.1` + Chromium `161.0.8219.4` in scratch directory (no repo dependency changes). Full details in Section 12. |

---

## 12. Playwright Browser Evidence-Upload E2E Verification (2026-12-30)

Executed using an isolated temporary Playwright `1.66.1` + Chromium `161.0.8219.4` installation inside the conversation scratch directory (removed after testing). Zero changes made to `package.json`, `pnpm-lock.yaml`, `pyproject.toml`, or `uv.lock`. All requests hit the real running Next.js frontend (`http://localhost:3000`), FastAPI backend (`http://127.0.0.1:8000`), PostgreSQL 16.8, Redis 7.4.2, and RustFS 1.1.0.

| # | Check | Status | Details |
| --- | --- | --- | --- |
| 1 | `/favicon.ico` | **PASS** | `HTTP 200`. |
| 2 | Login live `API Ready` badge | **PASS** | Displayed `API Ready` (no `UNAVAILABLE`, no internal dependency names). |
| 3 | Admin login & sidebar status | **PASS** | Redirected to `/dashboard`; sidebar displayed `Auth · Cases · Intake` / `Blockchain tracing pending`. |
| 4 | Create investigation & draft intake | **PASS** | `fc00f441-1c80-4757-b41f-588db6c909c2` / `e9c4e786-dcec-4e1f-a1d8-bfca710e1b7b` (`201 Created`). |
| 5 | File selection & PNG upload (`set_input_files`) | **PASS** | Button disabled before selection, enabled after; `POST .../evidence` → `201`; UI rendered attachment + full SHA-256; input cleanly reset (`value == ""`). |
| 6 | Duplicate upload handling | **PASS** | Re-uploading identical bytes returned `409 Conflict` and displayed UI error (`already attached`). |
| 7 | Invalid content upload error handling | **PASS** | Fake PNG bytes returned `400 Bad Request` and displayed UI `Intake error` alert. |
| 8 | File-input reuse | **PASS** | Second unique PNG uploaded cleanly on same input (`201`); UI showed `Evidence Attachments (2)` with both full SHA-256 digests. |
| 9 | Authenticated browser download | **PASS** | Clicking UI `Download (63 B)` link returned exact 63-byte original payload with matching SHA-256. |
| 10 | Reload persistence | **PASS** | Hard reload confirmed both attachments and digests persisted from PostgreSQL. |
| 11 | Direct DB & RustFS verification | **PASS** | Both rows and both RustFS objects verified byte-for-byte with matching SHA-256 (`bytes=63`, `sha_match=True`). |
| 12 | Unauthorized `VIEWER` download rejection | **PASS** | Fresh isolated browser context logged in as `VIEWER` received `HTTP 403`. |
| 13 | Console & network audit | **PASS** | Only 3 expected `4xx` responses (`401` logged-out `/me`, `409` duplicate upload, `400` invalid upload); zero `5xx`, zero `404` favicon, zero JS/hydration errors. |
| 14 | Cleanup | **PASS** | Both RustFS objects deleted (`object_exists == False`); all 5 DB tables returned to `0`; temporary servers stopped; temporary `scratch\pw-e2e` Playwright venv & Chromium cache completely deleted (`SCRATCH_PW_DELETED= True`). |

**Retained artifacts (conversation artifact directory only, outside repository):**
- `pw_login_ready.png`
- `pw_intake_evidence.png`

---

## 13. Remaining Limitations

- **Chrome DevTools MCP file-upload restriction:** `mcp_chrome_devtools_upload_file` remains restricted by its workspace-root policy; Playwright `set_input_files()` verified the complete browser upload/download flow cleanly instead.
- **Python warning:** Upstream `StarletteDeprecationWarning` (`starlette/testclient.py:41` — `httpx` deprecated in favor of `httpx2`); intentionally not suppressed.
- **Windows `psycopg3` async event loop:** `psycopg` async cannot run on Python's default Windows `ProactorEventLoop`. When launching `uvicorn` directly on Windows against `postgresql+psycopg://`, use a `SelectorEventLoop` (Linux/Docker uses `SelectorEventLoop` natively).
- **Redis immediate post-restart call:** An existing idle TCP socket throws one `ConnectionError` on the first command immediately following a server restart before `redis-py` reconnects on the next command (mitigated partially with `health_check_interval=30`).
- **Unrelated container:** Pre-existing exited container `quizzical_jones` (`hello-world`) was left untouched.
- **Production readiness:** Local Docker Compose setup does not include TLS, external secrets management, WORM/legal-hold immutability, or automated backup/restore verification.
