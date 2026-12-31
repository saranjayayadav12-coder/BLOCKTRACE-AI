# BLOCKTRACE AI — Operational Audit-Chain Integration Report

**Date:** 2026-12-31  
**Scope:** Integration of persistent, transaction-safe, per-investigation SHA-256 cryptographic audit chaining into the real BLOCKTRACE AI `investigation_audit_events` workflow, with PostgreSQL advisory-lock concurrency protection, reversible Alembic migration `0004_add_audit_hash_chain`, and a read-only verification service & CLI.  
**Git Status:** Uncommitted local changes only (no commits, no pushes, no remote modifications).  
**Phase Gate:** Phase 07 has **not** been started.

---

## 1. Database Schema Changes (`0004_add_audit_hash_chain`)

File: [0004_add_audit_hash_chain.py](file:///c:/BLOCKTRACE%20AI/apps/api/alembic/versions/0004_add_audit_hash_chain.py) (matching ORM model in [models.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/investigations/models.py)):

- Added 3 **nullable** columns to `investigation_audit_events`:
  - `chain_seq` (`INTEGER`, nullable)
  - `prev_hash` (`VARCHAR(64)`, nullable)
  - `event_hash` (`VARCHAR(64)`, nullable)
- Added unique index `uq_investigation_audit_events_inv_seq` on `(investigation_id, chain_seq)`.
- **Legacy historical-data treatment:** Pre-existing audit rows retain `NULL` across all three columns so they remain preserved untouched and explicitly distinguishable from cryptographically chained events. PostgreSQL treats `NULL` as distinct inside unique indexes, preventing collisions among legacy rows while guaranteeing collision-free sequence numbers on chained events.
- **Reversibility verified live:** Upgraded `0003` → `0004`, downgraded `0004` → `0003`, and re-upgraded `0003` → `0004 (head)` with zero audit-row deletions.

---

## 2. Event Lifecycle, Atomicity & Concurrency Strategy

Updated `_record_event()` in [service.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/investigations/service.py):

1. On PostgreSQL, acquires a **transaction-scoped per-investigation advisory lock**:
   ```sql
   SELECT pg_advisory_xact_lock(hashtextextended(:inv_id, 0))
   ```
   - Concurrent writes to the **same** investigation serialize safely with zero forks or sequence collisions.
   - Concurrent writes across **different** investigations execute in parallel.
2. Reads the latest chained row (`chain_seq IS NOT NULL ORDER BY chain_seq DESC LIMIT 1`). Starts at `chain_seq=0`, `prev_hash="0" * 64` (`GENESIS_HASH`) when no chained event exists yet.
3. Generates `event_id` and UTC `created_at` before hashing, computes `event_hash` using `compute_event_hash()` from [audit_chain.py](file:///c:/BLOCKTRACE%20AI/services/evidence/audit_chain.py) (canonical sorted JSON + SHA-256).
4. Inserts and flushes inside the **exact same database transaction** as the business mutation:
   - Rolled-back business operations never leave orphan audit records.
   - Failed audit writes roll back the business mutation.

---

## 3. Read-Only Verification Service & CLI

- **Service:** [audit_verify.py](file:///c:/BLOCKTRACE%20AI/apps/api/app/modules/investigations/audit_verify.py)
  - `verify_investigation_audit_chain(session, investigation_id)`
  - `verify_all_investigation_audit_chains(session)`
  - Strictly read-only; separates legacy unchained rows (`chain_seq IS NULL`) from chained rows, flags partially populated chain columns, and verifies sequential ordering, `prev_hash` links, and recomputed `event_hash` SHA-256 digests.
- **CLI:** [verify_audit_chains.py](file:///c:/BLOCKTRACE%20AI/scripts/verify_audit_chains.py)
  - Usage: `uv run python scripts/verify_audit_chains.py [--investigation-id <uuid>]`
  - Exit code `0` when all inspected chains are valid, `1` if any chain fails.
  - Executed live: `OK: No investigations found (0 chains inspected).`

---

## 4. Checkpoint Security & Honest Trust Boundary

- Existing checkpoint signing in [audit_chain.py](file:///c:/BLOCKTRACE%20AI/services/evidence/audit_chain.py) uses **symmetric `HMAC-SHA256`** with `key_id` rotation and constant-time comparison (`hmac.compare_digest`).
- **Important distinction:** `HMAC-SHA256` is symmetric authentication, **not** an asymmetric public-key digital signature. Independent third-party auditors cannot verify checkpoints without possessing the shared secret.
- Signing keys are **never** hardcoded in source code or stored in ordinary application database rows.
- For genuine third-party non-repudiation in production, migrate checkpoint signing to asymmetric `Ed25519` (KMS/HSM) and retain checkpoints externally from the primary PostgreSQL instance.

---

## 5. Live PostgreSQL Concurrency & Regression Results

New live test: [test_live_audit_chain.py](file:///c:/BLOCKTRACE%20AI/tests/integration/test_live_audit_chain.py)

Verified against **real PostgreSQL 16.8**:
- **8 concurrent independent sessions** writing to the same investigation (`inv_a`: 1 `CREATED` + 8 `UPDATED` = `9` chained events, contiguous `0..8`, `valid=True`).
- **3 concurrent independent sessions** writing in parallel to a second investigation (`inv_b`: 1 `CREATED` + 3 `UPDATED` = `4` chained events, `valid=True`).
- **Rollback atomicity:** rolled-back event left zero persisted audit records.
- **Live tamper detection:** modifying `event_type` at `chain_seq=2` via raw SQL caused `verify_investigation_audit_chain()` to return `valid=False`, `failure_index=2`, `reason` containing `"mismatch"`.
- **Legacy coexistence:** pre-`0004` `NULL`-column row counted accurately as `legacy_unchained_count=1` without breaking the chained sequence (`chained_event_count=4`, `valid=True`).
- **Cleanup verified:** all isolated test rows deleted cleanly.

| Gate | Result |
| --- | --- |
| Alembic `0003` → `0004` → `0003` → `0004 (head)` | **PASS** |
| Read-only CLI `scripts/verify_audit_chains.py` | **PASS** |
| Ruff check / format | **PASS** (`All checks passed!`, `102 files already formatted`) |
| Mypy | **PASS** (`Success: no issues found in 71 source files`) |
| Full Pytest (`RUN_LIVE_INTEGRATION=1`) | **PASS (`49 passed, 0 failed, 0 skipped, 1 warning in 29.39s`)** |
| Frontend (`test`, `typecheck`, `lint`, `build`) | **PASS** (`13/13`, `5/5`, `5/5`, `18/18` static pages) |
| Dependency audits (`pip-audit`, `pnpm audit`) | **PASS** (`No known vulnerabilities found`) |

---

## 6. Remaining Limitations

- **Superuser chain rewrite:** A PostgreSQL superuser can rewrite an entire chain from genesis unless independently retained signed checkpoints are verified against the live tip.
- **Symmetric checkpoint signing:** `HMAC-SHA256` requires shared secret custody; asymmetric `Ed25519`/KMS signing is a future production upgrade.
- **Intake processing events:** `intake_processing_events` chaining can follow the same pattern in a future migration if required.
- **Upstream warning:** `StarletteDeprecationWarning` (`starlette/testclient.py:41`) remains unsuppressed.
