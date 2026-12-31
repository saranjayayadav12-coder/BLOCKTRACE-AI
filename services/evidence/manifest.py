"""Canonical evidence integrity manifests for independent verification."""

import hashlib
import hmac
from dataclasses import dataclass
from datetime import UTC, datetime

from services.evidence.audit_chain import canonical_json

MANIFEST_VERSION = "1.0.0"


@dataclass(frozen=True)
class EvidenceManifestEntry:
    """Single evidence object entry recorded inside an integrity manifest."""

    attachment_id: str
    object_key: str
    original_filename: str
    content_type: str
    size_bytes: int
    sha256_digest: str
    version_id: str | None = None
    legal_hold_status: str | None = None
    retention_mode: str | None = None
    retain_until: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "attachment_id": self.attachment_id,
            "content_type": self.content_type,
            "legal_hold_status": self.legal_hold_status,
            "object_key": self.object_key,
            "original_filename": self.original_filename,
            "retain_until": self.retain_until,
            "retention_mode": self.retention_mode,
            "sha256_digest": self.sha256_digest,
            "size_bytes": self.size_bytes,
            "version_id": self.version_id,
        }


@dataclass(frozen=True)
class EvidenceManifest:
    """Self-verifying canonical manifest covering an investigation's evidence set."""

    investigation_id: str
    generated_at: str
    manifest_version: str
    entries: tuple[EvidenceManifestEntry, ...]
    manifest_sha256: str

    def body_dict(self) -> dict[str, object]:
        return {
            "entries": [e.as_dict() for e in self.entries],
            "generated_at": self.generated_at,
            "investigation_id": self.investigation_id,
            "manifest_version": self.manifest_version,
        }


def build_evidence_manifest(
    investigation_id: str,
    entries: list[EvidenceManifestEntry],
    *,
    generated_at: str | None = None,
) -> EvidenceManifest:
    """Build a deterministic SHA-256-sealed evidence integrity manifest."""
    sorted_entries = tuple(sorted(entries, key=lambda e: (e.attachment_id, e.object_key)))
    ts = generated_at or datetime.now(tz=UTC).isoformat()
    body = {
        "entries": [e.as_dict() for e in sorted_entries],
        "generated_at": ts,
        "investigation_id": investigation_id,
        "manifest_version": MANIFEST_VERSION,
    }
    digest = hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()
    return EvidenceManifest(
        investigation_id=investigation_id,
        generated_at=ts,
        manifest_version=MANIFEST_VERSION,
        entries=sorted_entries,
        manifest_sha256=digest,
    )


def verify_evidence_manifest(manifest: EvidenceManifest) -> tuple[bool, str]:
    """Verify that manifest contents match the recorded manifest_sha256."""
    recomputed = hashlib.sha256(canonical_json(manifest.body_dict()).encode("utf-8")).hexdigest()
    if not hmac.compare_digest(manifest.manifest_sha256, recomputed):
        return False, "Evidence manifest SHA-256 mismatch (manifest tampered)."
    return True, "Evidence manifest digest verified."


def verify_evidence_object(entry: EvidenceManifestEntry, content: bytes) -> tuple[bool, str]:
    """Verify downloaded evidence bytes against size and SHA-256 digest."""
    if len(content) != entry.size_bytes:
        return False, (
            f"Size mismatch: expected {entry.size_bytes} bytes, got {len(content)} bytes."
        )
    actual_sha = hashlib.sha256(content).hexdigest()
    if not hmac.compare_digest(actual_sha, entry.sha256_digest):
        return False, "Evidence object SHA-256 mismatch (content corrupted or tampered)."
    return True, "Evidence object bytes and SHA-256 verified."
