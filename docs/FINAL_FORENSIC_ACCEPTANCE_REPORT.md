# BLOCKTRACE AI — Final Forensic Acceptance Report (Pre-Phase 07)

**Date:** 2026-12-31  
**Scope:** Complete pre-Phase 07 acceptance verification covering Phases 01–06, investigation audit hash chains, **separate victim-intake audit hash chains**, HMAC checkpoint security, isolated migration safety, live PostgreSQL concurrency, API/UI integrity statuses, and full regression gates.  
**Git Status:** Uncommitted local changes only (no commits, no pushes, no remote modifications).  
**Phase Gate:** Phase 07 has **not** been started.

---

## Final Acceptance Verdict: **ACCEPTED (Pre-Phase 07 Development Baseline)**

Every required implementation, integrity, migration, concurrency, intake checkpoint, security, and regression acceptance criterion passed with fresh reproducible evidence (`56/56` backend tests including `11` live PostgreSQL/Redis/RustFS/blockchain tests, `0` skipped, `0` failed, `0` vulnerabilities). External production infrastructure items are explicitly classified as **EXTERNAL OPERATIONAL LIMITATION** below and are not misrepresented as implemented.

---

## 1. Architecture Implemented

- **Investigation Audit Chain** (`investigation_audit_events`, migration `0004_add_audit_hash_chain`):
  - Per-investigation `pg_advisory_xact_lock(hashtextextended(:inv_id, 0))`, canonical sorted JSON + SHA-256, unique index `(investigation_id, chain_seq)`.
  - API & UI expose live-verified `chain_status` (`CHAINED_VERIFIED`, `LEGACY_UNCHAINED`, `INVALID`), `chain_seq`, and `event_hash`.
- **Separate Victim-Intake Audit Chain** (`intake_processing_events`, migration `0005_add_intake_audit_hash_chain`):
  - Strictly separate from investigation chains using domain-separated scope/lock key `f"intake:{intake_id}"`.
  - Nullable `chain_seq`, `prev_hash`, `event_hash` + unique index `uq_intake_processing_events_intake_seq`.
  - Read-only verifier: [audit_verify.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intake/audit_verify.py).
  - API & UI expose live-verified `CHAINED_VERIFIED` / `LEGACY_UNCHAINED` / `INVALID`, `#chain_seq`, and truncated `event_hash`.
- **Checkpoint Export & Verification CLI** ([verify_audit_chains.py](file:///c:/BLOCKTRACE%20AI/scripts/verify_audit_chains.py)):
  - Reuses existing [audit_chain.py](file:///c:/BLOCKTRACE%20AI/services/evidence/audit_chain.py) `HMAC-SHA256` signing infrastructure (no second cryptographic implementation).
  - Key-ID rotation support, constant-time `hmac.compare_digest`, overwrite refusal, strict JSON/field validation, and exit `1` on any integrity/checkpoint/scope failure without leaking secret keys.
  - **Scope isolation:** investigation checkpoints bind to `<investigation_id>`; victim-intake checkpoints bind strictly to `intake:<intake_id>`. Swapping a checkpoint across intake submissions or between investigation and intake entities fails closed with exit `1` (`Checkpoint identifier scope mismatch.`).
  - **Status distinctions preserved:**
    - `CHAINED_VERIFIED`: internally valid SHA-256 chain (detects modification, reordering, middle deletion, sequence gaps).
    - **Externally checkpoint-verified** (`[CHECKPOINT VERIFIED]`): internally valid chain **and** matches retained `HMAC-SHA256` checkpoint (`tip_hash`, `event_count`, `signature`, `key_id`, `scope_id`).
    - `LEGACY_UNCHAINED`: pre-migration rows with `NULL` chain columns (never misrepresented as cryptographically verified).
    - `INVALID` / `[CHECKPOINT FAILED]`: tampered event, missing/deleted tail or entire chain, bad signature, wrong key, malformed JSON, or scope mismatch.

### CLI Commands & Environment Variables
- `AUDIT_CHECKPOINT_SIGNING_KEY`: symmetric `HMAC-SHA256` secret (`>= 32` characters, never logged, never stored in PostgreSQL).
- `AUDIT_CHECKPOINT_KEY_ID`: key identifier (default: `default-hmac-v1`).

```powershell
# Export signed victim-intake checkpoint (refuses to overwrite existing file)
uv run python scripts/verify_audit_chains.py --intake-id <uuid> --export-checkpoint path/to/intake_cp.json

# Verify live PostgreSQL victim-intake chain against retained checkpoint
uv run python scripts/verify_audit_chains.py --intake-id <uuid> --verify-checkpoint path/to/intake_cp.json

# Read-only internal verification (single intake or all intakes)
uv run python scripts/verify_audit_chains.py --intake-id <uuid>
uv run python scripts/verify_audit_chains.py --all-intakes
```

---

## 2. Files Changed / Added in This Remediation

- [0005_add_intake_audit_hash_chain.py](file:///c:/BLOCKTRACE%20AI/apps/api/alembic/versions/0005_add_intake_audit_hash_chain.py) *(new)*
- [models.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intake/models.py)
- [schemas.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intake/schemas.py)
- [audit_verify.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intake/audit_verify.py) *(new)*
- [service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/intake/service.py)
- [verify_audit_chains.py](file:///c:/BLOCKTRACE%20AI/scripts/verify_audit_chains.py) *(extended for `--intake-id`, `--all-intakes`, strict JSON/scope validation)*
- [index.ts](file:///c:/BLOCKTRACE%20AI/packages/shared-types/src/index.ts)
- [page.tsx](file:///c:/BLOCKTRACE%20AI/apps/web/src/app/(workspace)/investigations/[id]/intake/page.tsx)
- [test_checkpoint_security.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_checkpoint_security.py) *(new)*
- [test_live_intake_audit_chain.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_intake_audit_chain.py) *(extended with full PostgreSQL intake checkpoint CLI security suite)*
- [test_live_migrations.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_migrations.py) *(new)*

---

## 3. Exact Test Execution Results (Fresh Run, 2026-12-31)

### Backend (`$env:RUN_LIVE_INTEGRATION="1"; uv run pytest -v`)
- **`56 passed, 0 failed, 0 skipped, 1 warning in 74.90s`**
  - **Live Integration Tests (`11` total — real PostgreSQL, Redis, RustFS, Blockstream, Alchemy):**
    - `tests/integration/test_live_audit_chain.py` (`3/3` PASS) — 8-way concurrent writes, rollback, SQL tamper, legacy NULL coexistence, tail truncation, CLI entire-chain deletion (`exit 1` / `exit 0`), overwrite refusal, 5x concurrent HTTP `PATCH` (`1×200`, `4×409`), tampered `event_type` → `INVALID` (no `500`).
    - `tests/integration/test_live_intake_audit_chain.py` (`2/2` PASS):
      - `test_live_postgres_intake_audit_chain_concurrency_and_tamper`: 6-way concurrent writes on intake A + 3 parallel on intake B, rollback, SQL metadata tamper, deleted middle event gap detection, legacy NULL coexistence.
      - `test_live_postgres_intake_checkpoint_cli_security`: all 10+ CLI security scenarios against real PostgreSQL with isolated submissions (`intake_a`, `intake_b`, `intake_c`):
        1. Valid checkpoint export for `intake_a`, `intake_b`, `intake_c` (`exit 0`, scope `intake:<id>`, zero secret leakage).
        2. Verify unchanged `intake_a` against its checkpoint (`exit 0`, `[CHECKPOINT VERIFIED]`).
        3. Tail deletion (`chain_seq=2` deleted on `intake_a`): internal prefix check returns `0`, checkpoint verify returns `1` (`[CHECKPOINT FAILED]`).
        4. Entire-chain deletion (all events deleted on `intake_a`): checkpoint verify returns `1` (`[CHECKPOINT FAILED]`).
        5. Event metadata tampering on `intake_c`: both internal verify and checkpoint verify return `1` (`[INVALID CHAIN]`).
        6. Modified checkpoint signature: returns `1` (`[CHECKPOINT FAILED]`).
        7. Cross-intake swap (`intake_a` checkpoint verified against `intake_b`): returns `1` (`scope mismatch`).
        8. Unaffected `intake_b` verified against its own checkpoint: returns `0` (`[CHECKPOINT VERIFIED]`).
        9. Overwrite refusal on re-export to existing file: returns `1` (`Refusing to overwrite`).
        10. Malformed JSON and missing required `tip_hash` field: return `1` cleanly with zero secret leakage. Also verified wrong signing key (`exit 1`), unknown `key_id` (`exit 1`), and mutually exclusive `--investigation-id` + `--intake-id` (`exit 1`).
    - `tests/integration/test_live_migrations.py` (`1/1` PASS) — isolated disposable PostgreSQL DB (`base → 0003 → legacy row → 0004 → 0005 → unique constraint → downgrade 0003 → re-upgrade 0005`), zero data loss, temp DB dropped.
    - `tests/integration/test_live_blockchain.py` (`2/2` PASS) — live Blockstream Bitcoin mainnet + live Alchemy Ethereum mainnet.
    - `tests/integration/test_live_infrastructure.py` (`3/3` PASS) — live RustFS S3 lifecycle/privacy/SHA-256/bad creds, live Redis PING + distributed rate limiter, live `/health` & `/ready`.
  - **Unit / Isolated Tests (`45` total):**
    - `test_checkpoint_security.py` (`2/2` PASS) — modified payload, investigation ID, tip hash, signature, wrong key, unknown `key_id`, unsupported algorithm, tip mismatch, event-count mismatch, key rotation, malformed JSON, missing fields, short key, zero secret leakage.
    - `test_forensic_integrity.py` (`4/4` PASS), `test_auth.py` (`7/7` PASS), `test_blockchain.py` (`6/6` PASS), `test_foundation.py` (`17/17` PASS), `test_intake.py` (`6/6` PASS), `test_investigations.py` (`3/3` PASS).

### Static & Security Gates
- `uv run ruff check .`: **PASS** (`All checks passed!`)
- `uv run ruff format --check .`: **PASS** (`112 files already formatted`)
- `uv run mypy apps services scripts`: **PASS** (`Success: no issues found in 74 source files`)
- `uv run pip-audit`: **PASS** (`No known vulnerabilities found`)
- `pnpm test`: **PASS** (`13/13 passed`)
- `pnpm typecheck`: **PASS** (`5/5 tasks`)
- `pnpm lint`: **PASS** (`5/5 tasks`, `--max-warnings 0`)
- `pnpm build`: **PASS** (`18/18` static pages)
- `pnpm audit`: **PASS** (`No known vulnerabilities found`)

### Infrastructure & Migration State
- Docker Compose: `postgres`, `redis`, `rustfs` all `Up (healthy)`.
- Dev DB Alembic head: `0005_add_intake_audit_hash_chain (head)`.

---

## 4. Remaining Limitations (Classified Honestly)

| Item | Classification | Detail |
| --- | --- | --- |
| Symmetric `HMAC-SHA256` checkpoints | **EXTERNAL OPERATIONAL LIMITATION** | Shared-secret authentication, **not** asymmetric public-key `Ed25519`/KMS non-repudiation. |
| Off-site / WORM checkpoint retention | **EXTERNAL OPERATIONAL LIMITATION** | CLI supports export/verify to external paths; scheduled off-site immutable storage is not configured locally. |
| Existing `blocktrace-evidence` Object Lock | **EXTERNAL OPERATIONAL LIMITATION** | Current bucket lacks Versioning & Object Lock (verified read-only); requires migrating to a new Object Lock-enabled bucket before production WORM claims. |
| Automated encrypted backups & TLS | **EXTERNAL OPERATIONAL LIMITATION** | Local Docker Compose setup does not include automated off-host backups, TLS termination, or KMS/Vault secrets. |
| `StarletteDeprecationWarning` | **LOW (Upstream)** | `starlette/testclient.py:41` (`httpx` → `httpx2`); intentionally not suppressed. |
| Windows `SelectorEventLoop` | **LOW (Environment)** | Required when running `uvicorn` directly on Windows Python 3.12 with `psycopg` async (Linux/Docker uses it natively). |
