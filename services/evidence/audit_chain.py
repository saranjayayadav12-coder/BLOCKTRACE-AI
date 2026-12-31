"""Tamper-evident per-investigation SHA-256 audit hash chaining and signed checkpoints.

Trust-boundary disclaimer:
- A hash chain stored solely inside PostgreSQL detects accidental corruption and
  naive modification, but CANNOT defeat a sufficiently privileged attacker who
  rewrites the entire chain from the genesis event.
- Independently retained, signed checkpoints establish an external trust boundary:
  any rewrite of historical events produces a tip hash that disagrees with the
  externally archived checkpoint.
- This stdlib implementation uses key-ID-versioned HMAC-SHA256 for zero extra
  dependencies in local/single-operator environments. Production deployments with
  independent third-party auditors should use asymmetric signatures (e.g., Ed25519
  via KMS/HSM) so verifiers only hold public keys.
- Signing keys must NEVER be hardcoded in source code or stored in ordinary DB rows.
"""

import hashlib
import hmac
import json
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

GENESIS_HASH = "0" * 64
CANONICAL_VERSION = "1.0.0"


def canonical_json(payload: dict[str, Any]) -> str:
    """Serialize a mapping deterministically for cryptographic hashing."""
    return json.dumps(
        payload,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=True,
        default=str,
    )


def compute_event_hash(prev_hash: str, event_record: dict[str, Any]) -> str:
    """Compute SHA-256 over previous event hash and canonical event JSON."""
    serialized = canonical_json(event_record)
    digest_input = f"{prev_hash}:{serialized}".encode()
    return hashlib.sha256(digest_input).hexdigest()


@dataclass(frozen=True)
class ChainedAuditEvent:
    """Audit event bound to its predecessor via SHA-256 hash chaining."""

    seq: int
    event_id: str
    investigation_id: str
    event_type: str
    actor_id: str | None
    metadata: dict[str, Any]
    created_at: str
    prev_hash: str
    event_hash: str

    def core_payload(self) -> dict[str, Any]:
        return {
            "seq": self.seq,
            "event_id": self.event_id,
            "investigation_id": self.investigation_id,
            "event_type": self.event_type,
            "actor_id": self.actor_id,
            "metadata": self.metadata,
            "created_at": self.created_at,
        }


@dataclass(frozen=True)
class ChainVerificationResult:
    """Structured result of verifying a per-investigation audit chain."""

    valid: bool
    event_count: int
    tip_hash: str
    failure_index: int | None = None
    reason: str | None = None


@dataclass(frozen=True)
class SignedAuditCheckpoint:
    """Independently retainable signed checkpoint with key-ID rotation support."""

    investigation_id: str
    event_count: int
    tip_seq: int
    tip_hash: str
    created_at: str
    key_id: str
    algorithm: str
    signature: str
    canonical_version: str = CANONICAL_VERSION

    def signing_payload(self) -> str:
        return canonical_json(
            {
                "algorithm": self.algorithm,
                "canonical_version": self.canonical_version,
                "created_at": self.created_at,
                "event_count": self.event_count,
                "investigation_id": self.investigation_id,
                "key_id": self.key_id,
                "tip_hash": self.tip_hash,
                "tip_seq": self.tip_seq,
            }
        )


def build_chain(raw_events: list[dict[str, Any]]) -> list[ChainedAuditEvent]:
    """Deterministically link ordered raw events into a SHA-256 hash chain."""
    chained: list[ChainedAuditEvent] = []
    prev_hash = GENESIS_HASH
    for idx, raw in enumerate(raw_events):
        meta: dict[str, Any] = dict(raw.get("metadata") or {})
        core: dict[str, Any] = {
            "seq": idx,
            "event_id": str(raw["event_id"]),
            "investigation_id": str(raw["investigation_id"]),
            "event_type": str(raw["event_type"]),
            "actor_id": str(raw["actor_id"]) if raw.get("actor_id") is not None else None,
            "metadata": meta,
            "created_at": str(raw["created_at"]),
        }
        event_hash = compute_event_hash(prev_hash, core)
        chained.append(
            ChainedAuditEvent(
                seq=idx,
                event_id=str(core["event_id"]),
                investigation_id=str(core["investigation_id"]),
                event_type=str(core["event_type"]),
                actor_id=str(core["actor_id"]) if core["actor_id"] is not None else None,
                metadata=meta,
                created_at=str(core["created_at"]),
                prev_hash=prev_hash,
                event_hash=event_hash,
            )
        )
        prev_hash = event_hash
    return chained


def verify_chain(events: list[ChainedAuditEvent]) -> ChainVerificationResult:
    """Verify sequential ordering, linkage, and per-event SHA-256 digests."""
    if not events:
        return ChainVerificationResult(valid=True, event_count=0, tip_hash=GENESIS_HASH)

    expected_prev = GENESIS_HASH
    expected_inv = events[0].investigation_id
    for idx, ev in enumerate(events):
        if ev.investigation_id != expected_inv:
            return ChainVerificationResult(
                valid=False,
                event_count=len(events),
                tip_hash=expected_prev,
                failure_index=idx,
                reason="Cross-investigation event detected in audit chain.",
            )
        if ev.seq != idx:
            return ChainVerificationResult(
                valid=False,
                event_count=len(events),
                tip_hash=expected_prev,
                failure_index=idx,
                reason=f"Sequence gap or reorder detected (expected seq={idx}, got seq={ev.seq}).",
            )
        if not hmac.compare_digest(ev.prev_hash, expected_prev):
            return ChainVerificationResult(
                valid=False,
                event_count=len(events),
                tip_hash=expected_prev,
                failure_index=idx,
                reason="Previous-event hash link mismatch (possible deletion or insertion).",
            )
        recomputed = compute_event_hash(expected_prev, ev.core_payload())
        if not hmac.compare_digest(ev.event_hash, recomputed):
            return ChainVerificationResult(
                valid=False,
                event_count=len(events),
                tip_hash=expected_prev,
                failure_index=idx,
                reason="Event SHA-256 digest mismatch (event payload tampered).",
            )
        expected_prev = ev.event_hash

    return ChainVerificationResult(
        valid=True,
        event_count=len(events),
        tip_hash=expected_prev,
    )


def create_signed_checkpoint(
    investigation_id: str,
    events: list[ChainedAuditEvent],
    *,
    key_id: str,
    secret_key: bytes,
    created_at: str | None = None,
) -> SignedAuditCheckpoint:
    """Sign the verified tip of an audit chain using HMAC-SHA256."""
    if not key_id.strip():
        raise ValueError("key_id must be non-empty.")
    if len(secret_key) < 32:
        raise ValueError("Signing key must be at least 32 bytes.")
    verification = verify_chain(events)
    if not verification.valid:
        raise ValueError(f"Cannot checkpoint invalid audit chain: {verification.reason}")

    ts = created_at or datetime.now(tz=UTC).isoformat()
    tip_seq = events[-1].seq if events else -1
    checkpoint = SignedAuditCheckpoint(
        investigation_id=investigation_id,
        event_count=verification.event_count,
        tip_seq=tip_seq,
        tip_hash=verification.tip_hash,
        created_at=ts,
        key_id=key_id,
        algorithm="HMAC-SHA256",
        signature="",
    )
    sig = hmac.new(
        secret_key,
        checkpoint.signing_payload().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    return SignedAuditCheckpoint(
        investigation_id=checkpoint.investigation_id,
        event_count=checkpoint.event_count,
        tip_seq=checkpoint.tip_seq,
        tip_hash=checkpoint.tip_hash,
        created_at=checkpoint.created_at,
        key_id=checkpoint.key_id,
        algorithm=checkpoint.algorithm,
        signature=sig,
        canonical_version=checkpoint.canonical_version,
    )


def verify_checkpoint(
    checkpoint: SignedAuditCheckpoint,
    keyring: dict[str, bytes],
    *,
    expected_tip_hash: str | None = None,
    expected_event_count: int | None = None,
) -> tuple[bool, str]:
    """Verify checkpoint signature using a rotated keyring and optional chain tip."""
    secret = keyring.get(checkpoint.key_id)
    if secret is None:
        return False, f"Unknown signing key_id: {checkpoint.key_id}"
    if checkpoint.algorithm != "HMAC-SHA256":
        return False, f"Unsupported checkpoint algorithm: {checkpoint.algorithm}"

    expected_sig = hmac.new(
        secret,
        checkpoint.signing_payload().encode("utf-8"),
        hashlib.sha256,
    ).hexdigest()
    if not hmac.compare_digest(checkpoint.signature, expected_sig):
        return False, "Checkpoint signature verification failed."
    if expected_tip_hash is not None and not hmac.compare_digest(
        checkpoint.tip_hash, expected_tip_hash
    ):
        return False, "Checkpoint tip hash does not match current audit chain tip."
    if expected_event_count is not None and checkpoint.event_count != expected_event_count:
        return False, "Checkpoint event count does not match current audit chain."
    return True, "Checkpoint signature and chain anchor verified."
