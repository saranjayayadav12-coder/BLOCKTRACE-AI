"""Forensic audit-chain, evidence manifest, adversarial security & concurrency tests."""

import hashlib
import os
from dataclasses import replace

import pytest
from apps.api.app.modules.intake.validation import validate_evidence_file
from services.blockchain.errors import ProviderUnavailableError
from services.blockchain.http import validate_provider_base_url
from services.evidence.audit_chain import (
    GENESIS_HASH,
    build_chain,
    create_signed_checkpoint,
    verify_chain,
    verify_checkpoint,
)
from services.evidence.manifest import (
    EvidenceManifestEntry,
    build_evidence_manifest,
    verify_evidence_manifest,
    verify_evidence_object,
)


def _sample_raw_events(inv_id: str = "inv-1") -> list[dict[str, object]]:
    return [
        {
            "event_id": "e1",
            "investigation_id": inv_id,
            "event_type": "CREATED",
            "actor_id": "u1",
            "metadata": {"title": "Case A"},
            "created_at": "2026-12-31T00:00:00+00:00",
        },
        {
            "event_id": "e2",
            "investigation_id": inv_id,
            "event_type": "UPDATED",
            "actor_id": "u1",
            "metadata": {"fields": ["severity"]},
            "created_at": "2026-12-31T00:01:00+00:00",
        },
        {
            "event_id": "e3",
            "investigation_id": inv_id,
            "event_type": "STATUS_CHANGED",
            "actor_id": "u2",
            "metadata": {"to": "UNDER_INVESTIGATION"},
            "created_at": "2026-12-31T00:02:00+00:00",
        },
    ]


def test_audit_chain_detects_all_tampering_vectors() -> None:
    chain = build_chain(_sample_raw_events())
    ok = verify_chain(chain)
    assert ok.valid is True
    assert ok.event_count == 3
    assert ok.tip_hash == chain[-1].event_hash

    # 1. Modified payload
    tampered_mod = list(chain)
    tampered_mod[1] = replace(tampered_mod[1], metadata={"fields": ["TAMPERED"]})
    assert verify_chain(tampered_mod).valid is False

    # 2. Deleted middle event
    tampered_del = [chain[0], chain[2]]
    assert verify_chain(tampered_del).valid is False

    # 3. Reordered events
    tampered_reorder = [chain[1], chain[0], chain[2]]
    assert verify_chain(tampered_reorder).valid is False

    # 4. Inserted foreign event
    extra = build_chain(_sample_raw_events("inv-2"))[0]
    tampered_insert = [chain[0], extra, chain[1], chain[2]]
    assert verify_chain(tampered_insert).valid is False

    # Empty chain anchors cleanly to GENESIS_HASH
    empty = verify_chain([])
    assert empty.valid is True and empty.tip_hash == GENESIS_HASH


def test_signed_checkpoint_and_key_rotation() -> None:
    key_v1 = os.urandom(32)
    key_v2 = os.urandom(32)
    chain = build_chain(_sample_raw_events())

    cp_v1 = create_signed_checkpoint("inv-1", chain, key_id="k1", secret_key=key_v1)
    keyring = {"k1": key_v1, "k2": key_v2}

    ok, _ = verify_checkpoint(
        cp_v1,
        keyring,
        expected_tip_hash=chain[-1].event_hash,
        expected_event_count=len(chain),
    )
    assert ok is True

    # Invalid signature detected
    bad_sig = replace(cp_v1, signature="0" * 64)
    ok_bad, _ = verify_checkpoint(bad_sig, keyring)
    assert ok_bad is False

    # Unknown key_id rejected
    ok_unknown, _ = verify_checkpoint(cp_v1, {"k2": key_v2})
    assert ok_unknown is False

    # Rewritten chain disagrees with retained checkpoint
    ok_tip, _ = verify_checkpoint(cp_v1, keyring, expected_tip_hash="f" * 64)
    assert ok_tip is False


def test_evidence_manifest_and_object_verification() -> None:
    payload = b"\x89PNG\r\n\x1a\nforensic-manifest-check"
    sha = hashlib.sha256(payload).hexdigest()
    entry = EvidenceManifestEntry(
        attachment_id="att-1",
        object_key="intake/inv-1/obj-1",
        original_filename="proof.png",
        content_type="image/png",
        size_bytes=len(payload),
        sha256_digest=sha,
        version_id="ver-1",
        legal_hold_status="ON",
    )
    manifest = build_evidence_manifest("inv-1", [entry])
    assert verify_evidence_manifest(manifest)[0] is True
    assert verify_evidence_object(entry, payload)[0] is True

    # Tampered manifest rejected
    tampered_entry = replace(entry, sha256_digest="a" * 64)
    tampered_manifest = replace(manifest, entries=(tampered_entry,))
    assert verify_evidence_manifest(tampered_manifest)[0] is False

    # Corrupted object bytes & wrong size rejected
    assert verify_evidence_object(entry, b"corrupted")[0] is False
    assert verify_evidence_object(entry, payload[:-1] + b"X")[0] is False


def test_adversarial_upload_mime_spoofing_and_path_traversal() -> None:
    # Path traversal sanitized or rejected
    png = b"\x89PNG\r\n\x1a\nvalid-png-header"
    safe = validate_evidence_file("../../etc/passwd.png", "image/png", png)
    assert ".." not in safe and "/" not in safe and "\\" not in safe

    # MIME spoofing: executable bytes disguised as PNG
    with pytest.raises(ValueError):
        validate_evidence_file("evil.png", "image/png", b"MZ\x90\x00fake-executable")

    # Disallowed SVG/HTML
    with pytest.raises(ValueError):
        validate_evidence_file("xss.svg", "image/svg+xml", b"<svg onload=alert(1)></svg>")

    # SSRF edge cases (IPv6 loopback, cloud metadata, HTTP scheme)
    for url in [
        "https://[::1]/api",
        "http://169.254.169.254/latest/meta-data",
        "https://192.168.1.1/api",
        "https://metadata.google.internal/computeMetadata/v1",
    ]:
        with pytest.raises(ProviderUnavailableError):
            validate_provider_base_url(url, provider="test")
