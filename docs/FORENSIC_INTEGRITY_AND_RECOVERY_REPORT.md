# BLOCKTRACE AI — Forensic Integrity, Evidence Vault Hardening & Disaster Recovery Report

**Date:** 2026-12-31  
**Scope:** Remediation following [PRE_PHASE_07_ENGINEERING_AUDIT.md](file:///c:/BLOCKTRACE%20AI/docs/PRE_PHASE_07_ENGINEERING_AUDIT.md) — cryptographic audit integrity, live RustFS 1.1.0 Object Lock/versioning/legal-hold verification, evidence manifests, isolated full-database disaster recovery testing, adversarial security tests, and warning investigation.  
**Git Status:** Uncommitted local changes only (no commits, no pushes, no remote modifications).  
**Phase Gate:** Phase 07 has **not** been started.

---

## 1. Workstream 1 — Cryptographic Audit Integrity

Implemented [audit_chain.py](file:///c:/BLOCKTRACE%20AI/services/evidence/audit_chain.py) (zero new dependencies, pure Python stdlib):

- **Canonical serialization:** `canonical_json()` (`sort_keys=True`, `separators=(",", ":")`, `ensure_ascii=True`).
- **Per-investigation SHA-256 hash chaining:** Anchored at `GENESIS_HASH = "0" * 64`; each event binds `prev_hash` + canonical event payload (`seq`, `event_id`, `investigation_id`, `event_type`, `actor_id`, `metadata`, `created_at`).
- **Tamper detection verified by unit tests** ([test_forensic_integrity.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_forensic_integrity.py)):
  - Modified event payload → detected (`valid=False`)
  - Deleted middle event → detected (`valid=False`)
  - Reordered events → detected (`valid=False`)
  - Inserted cross-investigation / foreign event → detected (`valid=False`)
- **Signed checkpoints with key rotation:** `create_signed_checkpoint()` and `verify_checkpoint()` using `HMAC-SHA256`, `key_id`, constant-time `hmac.compare_digest`, and multi-key `keyring` lookup. Verified invalid-signature rejection, unknown `key_id` rejection, and rewritten-chain tip mismatch detection.
- **Honest trust-boundary note:**
  - A hash chain stored solely inside PostgreSQL cannot defeat a database superuser who rewrites the chain from genesis.
  - Independently retained signed checkpoints establish an external trust boundary.
  - Symmetric `HMAC-SHA256` requires shared secret custody; production deployments with independent third-party auditors should migrate to asymmetric signatures (`Ed25519` via `cryptography` / KMS / HSM). Signing keys are **never** hardcoded or stored in ordinary DB rows.

---

## 2. Workstream 2 — Evidence Vault Hardening & Live RustFS 1.1.0 Capability Probe

Executed a real live probe against the running **RustFS 1.1.0** container using an isolated temporary bucket (`blocktrace-lock-probe-<uuid>`, cleaned up cleanly in `finally`):

| Capability | Live RustFS 1.1.0 Result |
| --- | --- |
| `create_bucket(..., ObjectLockEnabledForBucket=True)` | **SUPPORTED** |
| `put_bucket_versioning` / `get_bucket_versioning` (`Enabled`) | **SUPPORTED** |
| `get_object_lock_configuration` (`ObjectLockEnabled: Enabled`) | **SUPPORTED** |
| `put_object` returning `VersionId` | **SUPPORTED** (`PUT_OBJECT_VERSION_ID_RETURNED=True`) |
| `put_object_legal_hold` (`ON` / `OFF`) | **SUPPORTED** |
| Probe bucket cleanup | **OK** (`PROBE_BUCKET_CLEANUP=OK`) |

> **Important honesty note:** The existing `blocktrace-evidence` bucket was **not** altered destructively during this probe. Production evidence vaults should enable `ObjectLockEnabledForBucket=True` at bucket creation time with retention governance and legal-hold policies — simply using RustFS/MinIO without Object Lock enabled does **not** constitute immutable WORM storage.

Implemented [manifest.py](file:///c:/BLOCKTRACE%20AI/services/evidence/manifest.py):
- Deterministic canonical `EvidenceManifest` sealed with `manifest_sha256`.
- `verify_evidence_manifest()` detects tampered manifest entries.
- `verify_evidence_object()` enforces exact byte count + constant-time `SHA-256` comparison.

---

## 3. Workstream 3 — Disaster Recovery (Isolated Full-Database Test)

Executed a **full schema + data `pg_dump`** from primary PostgreSQL (read-only against primary) and restored into an isolated temporary database (`_blocktrace_dr_test_56cf1645`), then dropped the temp DB cleanly:

```text
DR_FULL_PG_DUMP=PASS bytes=32930 sha256=079655a3fd914c6b... dump_ms=485
DR_FULL_PG_RESTORE=PASS dr_db=_blocktrace_dr_test_56cf1645 tables=11 alembic_head=0003_create_victim_intake rto_ms=656
DR_TEMP_DB_CLEANUP=OK
```

- **Measured local dev RTO (PostgreSQL full schema + data restore):** `656 ms`.
- **RustFS export + restore with SHA-256 verification:** previously verified live (`65` bytes, SHA-256 match, cleaned up).
- **Production DR requirements still external (not automated locally):** encrypted off-site backup archive scheduling (`age`/KMS), configurable retention policies, WAL archiving for continuous RPO, and key escrow for signing/encryption keys.

---

## 4. Workstream 4 — Adversarial Security Testing

Added [test_forensic_integrity.py](file:///c:/BLOCKTRACE%20AI/apps/api/tests/test_forensic_integrity.py) verifying:
- **Path traversal:** `../../etc/passwd.png` sanitized with zero `..`, `/`, or `\`.
- **MIME spoofing:** `MZ` executable bytes disguised as `image/png` rejected (`ValueError`).
- **Disallowed active content:** SVG/HTML (`xss.svg`) rejected (`ValueError`).
- **SSRF edge cases:** IPv6 loopback (`[::1]`), AWS metadata (`http://169.254.169.254/...`), RFC1918 (`192.168.1.1`), and `metadata.google.internal` all rejected (`ProviderUnavailableError`).
- **Existing verified controls:** CSRF double-submit, `Origin` check, Argon2id, opaque hashed sessions, explicit `await db.commit()` across `auth` and `investigations`, `Content-Disposition` sanitization, `Cache-Control: no-store`, and fail-closed production rate limiting.

---

## 5. Workstream 6 — `StarletteDeprecationWarning` Investigation

- **Current versions:** `fastapi==0.170.3`, `starlette==1.11.2`, `httpx==0.29.0`, `httpx2` **not installed**.
- **Exact source:** `starlette/testclient.py:41` (`Using httpx with starlette.testclient is deprecated; install httpx2 instead.`).
- **Assessment:** Upstream deprecation warning only — does not indicate a defect in BLOCKTRACE AI. Live integration tests already use `httpx.AsyncClient(ASGITransport)` directly. Left unsuppressed rather than pulling an unrequested dependency swap into `uv.lock`.

---

## 6. Verification Results

| Gate | Command | Result |
| --- | --- | --- |
| Ruff check | `uv run ruff check .` | **PASS** (`All checks passed!`) |
| Ruff format | `uv run ruff format --check .` | **PASS** (`96 files already formatted`) |
| Mypy | `uv run mypy apps services scripts` | **PASS** (`Success: no issues found in 68 source files`) |
| Full Pytest (`RUN_LIVE_INTEGRATION=1`) | `uv run pytest -v` | **PASS (`48 passed, 0 failed, 0 skipped, 1 warning in 19.23s`)** |
| Live RustFS Object Lock probe | Isolated probe bucket | **PASS** (Object Lock, Versioning, `VersionId`, Legal Hold supported) |
| Isolated full PostgreSQL DR test | `pg_dump` → restore temp DB | **PASS** (`11` tables, `alembic_head=0003_create_victim_intake`, `rto_ms=656`) |

---

## 7. Remaining External Production Dependencies

1. Provision production evidence bucket with `ObjectLockEnabledForBucket=True` at creation time and explicit retention/legal-hold policies.
2. Migrate checkpoint signing to asymmetric `Ed25519` (KMS/HSM) for third-party auditor verification.
3. Deploy automated encrypted off-site backups (PostgreSQL + RustFS + external audit checkpoints) with scheduled restore drills.
4. Add TLS termination, external secrets management, centralized monitoring/alerting, and dedicated Esplora/RPC tiers.
5. Wire `audit_chain.py` persistence columns into a future migration only when DB schema evolution is explicitly approved.
