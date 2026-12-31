"""Explicit negative & rotation security tests for HMAC-SHA256 audit checkpoints."""

import json
import os
from dataclasses import replace
from pathlib import Path

import pytest
from services.evidence.audit_chain import (
    ChainedAuditEvent,
    SignedAuditCheckpoint,
    build_chain,
    create_signed_checkpoint,
    verify_checkpoint,
)


def _sample_chain(inv_id: str = "inv-sec-1") -> list[ChainedAuditEvent]:
    return build_chain(
        [
            {
                "event_id": "e1",
                "investigation_id": inv_id,
                "event_type": "CREATED",
                "actor_id": "u1",
                "metadata": {"case": "A"},
                "created_at": "2026-12-31T00:00:00+00:00",
            },
            {
                "event_id": "e2",
                "investigation_id": inv_id,
                "event_type": "UPDATED",
                "actor_id": "u1",
                "metadata": {"field": "severity"},
                "created_at": "2026-12-31T00:01:00+00:00",
            },
        ]
    )


def test_checkpoint_negative_vectors_and_no_secret_leakage() -> None:
    secret_k1 = b"SECRET_HMAC_KEY_ONE_" + os.urandom(16)
    secret_k2 = b"SECRET_HMAC_KEY_TWO_" + os.urandom(16)
    wrong_key = b"WRONG_SIGNING_KEY___" + os.urandom(16)
    keyring = {"k1": secret_k1, "k2": secret_k2}
    chain = _sample_chain()

    cp = create_signed_checkpoint("inv-sec-1", chain, key_id="k1", secret_key=secret_k1)
    ok, msg = verify_checkpoint(
        cp,
        keyring,
        expected_tip_hash=chain[-1].event_hash,
        expected_event_count=len(chain),
    )
    assert ok is True, msg

    # 1. Modified payload (event_count)
    ok, msg = verify_checkpoint(replace(cp, event_count=99), keyring)
    assert ok is False and secret_k1.decode("latin1") not in msg

    # 2. Modified investigation_id
    ok, msg = verify_checkpoint(replace(cp, investigation_id="inv-other"), keyring)
    assert ok is False and secret_k1.decode("latin1") not in msg

    # 3. Modified tip hash
    ok, msg = verify_checkpoint(replace(cp, tip_hash="a" * 64), keyring)
    assert ok is False

    # 4. Modified signature
    ok, msg = verify_checkpoint(replace(cp, signature="b" * 64), keyring)
    assert ok is False

    # 5. Incorrect signing key
    ok, msg = verify_checkpoint(cp, {"k1": wrong_key})
    assert ok is False and wrong_key.decode("latin1") not in msg

    # 6. Incorrect / unknown key_id
    ok, msg = verify_checkpoint(cp, {"k2": secret_k2})
    assert ok is False and "k1" in msg

    # 7. Unsupported algorithm rejected
    ok, _ = verify_checkpoint(replace(cp, algorithm="NONE"), keyring)
    assert ok is False

    # 8. Expected chain tip mismatch (truncation / rewrite)
    ok, _ = verify_checkpoint(cp, keyring, expected_tip_hash="0" * 64)
    assert ok is False

    # 9. Expected event count mismatch (missing events)
    ok, _ = verify_checkpoint(
        cp,
        keyring,
        expected_tip_hash=chain[-1].event_hash,
        expected_event_count=1,
    )
    assert ok is False

    # 10. Multi-key rotation preserves historical checkpoint verification
    cp_k2 = create_signed_checkpoint("inv-sec-1", chain, key_id="k2", secret_key=secret_k2)
    assert verify_checkpoint(cp, keyring)[0] is True
    assert verify_checkpoint(cp_k2, keyring)[0] is True


def test_checkpoint_malformed_json_and_missing_fields(tmp_path: Path) -> None:
    bad_file = tmp_path / "bad.json"
    bad_file.write_text("{not valid json", encoding="utf-8")
    with pytest.raises(json.JSONDecodeError):
        json.loads(bad_file.read_text(encoding="utf-8"))

    with pytest.raises(TypeError):
        SignedAuditCheckpoint(**{"investigation_id": "inv-1"})  # type: ignore[arg-type]

    with pytest.raises(ValueError, match="32 bytes"):
        create_signed_checkpoint("inv-1", _sample_chain(), key_id="k1", secret_key=b"too-short")
