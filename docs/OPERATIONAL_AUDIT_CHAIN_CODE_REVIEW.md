# BLOCKTRACE AI — Independent Read-Only Code Review: Operational Audit-Chain Integration

**Date:** 2026-12-31  
**Mode:** READ-ONLY (no application code modified, no migrations executed, no tests re-run, no commits/pushes).  
**Files Reviewed:**
1. `apps/api/app/modules/investigations/service.py`
2. `apps/api/app/modules/investigations/models.py`
3. `apps/api/app/modules/investigations/audit_verify.py`
4. `apps/api/alembic/versions/0004_add_audit_hash_chain.py`
5. `services/evidence/audit_chain.py`
6. `scripts/verify_audit_chains.py`
7. `tests/integration/test_live_audit_chain.py`
*(Plus cross-check of `apps/api/app/modules/investigations/schemas.py` lines 199–207.)*

---

## Executive Verdict: **CONDITIONAL PASS (Strong Application-Level Integrity; External Anchor Not Yet Operational)**

The database-level hash-chaining integration is **architecturally sound, atomic, and concurrency-safe on PostgreSQL**:
- Every investigation mutation creates exactly one chained audit event inside the same transaction.
- Per-investigation `pg_advisory_xact_lock(hashtextextended(:inv_id, 0))` + unique index `uq_investigation_audit_events_inv_seq` reliably prevent concurrent chain forks without serializing unrelated investigations.
- Migration `0004_add_audit_hash_chain` preserves legacy rows safely without deletion.

However, this review **explicitly distinguishes**:
- **Application-level tamper-evident integrity:** **IMPLEMENTED & VERIFIED** against real PostgreSQL for in-chain modifications, deletions, insertions, reorderings, gaps, partial columns, and concurrent appends.
- **Independently verifiable forensic integrity:** **NOT YET OPERATIONAL** — signed checkpoints exist only as unused utility functions (not persisted, not scheduled, not retained outside PostgreSQL, not auto-verified), `HMAC-SHA256` is symmetric (not asymmetric public-key signing), and tail truncation / entire-chain deletion cannot be detected without external checkpoints.

---

## Findings by Severity

### High Severity
1. **Tail truncation, final-event deletion & entire-chain deletion are undetectable without external checkpoints** (`audit_verify.py:58-66`, `audit_chain.py:143-144`).
   - Empty chains return `valid=True, tip_hash=GENESIS_HASH`. Deleting the last N events leaves a valid prefix.
   - **Why:** Inherent property of unanchored internal hash chains; requires independently retained checkpoints.
2. **Signed checkpoints are utility functions only — not operationally wired** (`services/evidence/audit_chain.py:187-247`).
   - `create_signed_checkpoint()` and `verify_checkpoint()` are **not** persisted, **not** scheduled, **not** exported outside PostgreSQL, and **not** automatically verified by `scripts/verify_audit_chains.py` or API routes.
   - Additionally, `HMAC-SHA256` is symmetric shared-secret authentication, **not** an asymmetric digital signature (`Ed25519` / KMS).

### Medium Severity
3. **REST API and UI do not expose chain status or hashes** (`schemas.py:199-207`, `service.py:680-706`).
   - `InvestigationAuditEventResponse` omits `chain_seq`, `prev_hash`, `event_hash`, and `chain_status` (`CHAINED` vs `LEGACY_UNCHAINED`). Callers consuming `GET /api/v1/investigations/{id}/audit` cannot distinguish legacy unchained rows from cryptographically chained events.
4. **Live concurrency test exercises `_record_event()` directly rather than concurrent HTTP mutations** (`test_live_audit_chain.py:82-98`).
   - It proves real PostgreSQL advisory-lock serialization on concurrent `_record_event()` calls, but does not test simultaneous `update_investigation()` / `assign_investigation()` HTTP flows, final-event deletion/truncation, or mid-transaction process crash recovery.
5. **Downgrade destroys hash-chain metadata** (`0004_add_audit_hash_chain.py:45-53`).
   - `downgrade()` safely preserves all audit **rows**, but drops `chain_seq`, `prev_hash`, and `event_hash` columns and the unique index — permanently discarding historical chain proofs if executed without backup.

### Low Severity
6. **Dead unreachable line after `return event`** (`service.py:213-214`).
   - Line 214 contains an unreachable `await session.flush()` immediately after `return event`.
7. **Duplicate validation block in `close_investigation()`** (`service.py:591-609`).
   - `expected_version` and `cleaned_reason` checks are duplicated verbatim.
8. **`verify_all_investigation_audit_chains()` runs sequential N+1 queries** (`audit_verify.py:102-110`).
   - Fine for small dev datasets; will need streaming/batching for large production investigation counts.

---

## File-by-File Review Summary

### 1. `apps/api/app/modules/investigations/service.py`
- **Event coverage (A): PASS.** All 6 mutation functions call `_record_event()`:
  - `create_investigation` (line 324 → `CREATED`)
  - `update_investigation` (line 486 → `UPDATED`, only when `changes` non-empty)
  - `assign_investigation` (line 529 → `ASSIGNED`, only when assignee changes)
  - `change_investigation_status` (line 570 → `STATUS_CHANGED`)
  - `close_investigation` (line 629 → `CLOSED`)
  - `reopen_investigation` (line 669 → `REOPENED`)
  - Zero mutation paths bypass `_record_event()`.
- **Transaction atomicity (B): PASS.** All mutations flush on the caller's `AsyncSession`, invoke `_record_event()` in the same transaction, and `investigations/router.py` calls `await db.commit()` before returning HTTP responses. A failed business mutation or audit write rolls back both atomically.
- **Concurrency (C): PASS.** Line 164 acquires `pg_advisory_xact_lock(hashtextextended(:inv_id, 0))` on PostgreSQL only (64-bit hash — negligible collision probability across distinct UUIDs). Transaction-scoped lock auto-releases on commit/rollback.
- **Minor defects:** Unreachable `await session.flush()` at line 214; duplicate guard block at lines 591–609.

### 2. `apps/api/app/modules/investigations/models.py`
- Defines nullable `chain_seq`, `prev_hash`, `event_hash` columns and unique index `uq_investigation_audit_events_inv_seq` on `(investigation_id, chain_seq)` (lines 103–130). Matches migration `0004`.

### 3. `apps/api/app/modules/investigations/audit_verify.py`
- Strictly read-only (no `INSERT`/`UPDATE`/`DELETE`/`flush`/`commit`).
- **Detects:** payload modification, middle-event deletion, event insertion, event reordering, sequence gaps, partial hash columns (lines 72–82), genesis modification, cross-investigation event injection.
- **Cannot detect without external checkpoint:** final-event deletion, chain truncation, entire-chain deletion.
- **Legacy handling:** Rows with all three chain columns `NULL` are counted under `legacy_unchained_count` and never passed to `verify_chain()` as verified.

### 4. `apps/api/alembic/versions/0004_add_audit_hash_chain.py`
- **Upgrade:** Safe, additive, nullable columns + unique index (PostgreSQL treats `NULL` as distinct, so legacy rows never collide).
- **Downgrade:** Drops unique index and the 3 chain columns; preserves audit rows themselves, but **destroys** chain metadata (`chain_seq`, `prev_hash`, `event_hash`).

### 5. `services/evidence/audit_chain.py`
- Deterministic canonical JSON (`sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=True`), SHA-256 hashing, constant-time `hmac.compare_digest`.
- Checkpoint helpers are **pure utilities only**; symmetric `HMAC-SHA256` with `key_id` rotation (explicitly not asymmetric public-key signing).

### 6. `scripts/verify_audit_chains.py`
- Clean read-only CLI using `db_manager.session()` and `sys.path` setup.
- Exit code `0` for valid chains, `1` for invalid. Does **not** accept or verify external checkpoint files yet.

### 7. `tests/integration/test_live_audit_chain.py`
- Uses **real PostgreSQL** (no mocks) gated by `RUN_LIVE_INTEGRATION=1`.
- Verifies: 8 concurrent sessions on `inv_a` (`9` chained events, `0..8`, `valid=True`), 3 concurrent sessions in parallel on `inv_b` (`4` chained events, `valid=True`), rollback atomicity, live SQL payload tampering (`valid=False`, `failure_index=2`), legacy `NULL` row coexistence, and cleanup.
- **Not tested:** concurrent full HTTP mutations, final-event deletion/truncation detection, checkpoint CLI integration, mid-request process crash recovery.

---

## Verified vs Unverified Capabilities

- **Verified:**
  - All 6 investigation mutations emit chained audit events atomically.
  - Per-investigation PostgreSQL advisory lock prevents concurrent chain forks.
  - Read-only verifier detects modification, middle deletion, insertion, reordering, sequence gaps, partial columns, and genesis tampering.
  - Legacy `NULL` rows coexist without being treated as cryptographically verified by the verifier/CLI.
- **Unverified / Not Implemented:**
  - External checkpoint persistence, scheduling, and CLI verification.
  - Asymmetric public-key (`Ed25519` / KMS) signatures for third-party auditors.
  - Detection of tail truncation, final-event deletion, or full-chain deletion.
  - API/UI exposure of `chain_seq`, `prev_hash`, `event_hash`, and `chain_status`.
  - Application-level chaining on `intake_processing_events`.

---

## Recommended Remediations (In Priority Order)

1. **Remove minor code hygiene defects** in `service.py` (unreachable line 214, duplicate guard lines 591–609).
2. **Expose chain metadata in `InvestigationAuditEventResponse`** (`chain_seq`, `event_hash`, and explicit `chain_status: "CHAINED" | "LEGACY_UNCHAINED"`) so the UI never implies legacy rows are cryptographically verified.
3. **Add `--checkpoint-file` / external checkpoint storage** to `scripts/verify_audit_chains.py` and schedule periodic checkpoint exports to independent storage outside PostgreSQL (preferring asymmetric `Ed25519`/KMS signing).
4. **Extend `test_live_audit_chain.py`** to test truncation detection against a retained checkpoint and concurrent HTTP lifecycle calls.
5. **Document downgrade warning** before any rollback of `0004_add_audit_hash_chain` (export chain proofs first).
