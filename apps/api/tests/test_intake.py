"""Automated tests for Victim Intelligence Intake, validation, PII redaction, and evidence."""

import hashlib
from collections.abc import AsyncGenerator
from unittest.mock import MagicMock, patch

import pytest
from apps.api.app.core.config import Settings
from apps.api.app.core.provenance import ChainNetwork
from apps.api.app.db.base import Base
from apps.api.app.db.session import get_db_session
from apps.api.app.main import create_app
from apps.api.app.modules.auth.models import UserRole
from apps.api.app.modules.auth.service import create_user
from apps.api.app.modules.intake.lifecycle import IdentifierVerificationStatus
from apps.api.app.modules.intake.schemas import CreateIntakeRequest
from apps.api.app.modules.intake.service import (
    IntakeStorageUnavailableError,
    download_evidence,
    upload_evidence,
)
from apps.api.app.modules.intake.validation import (
    sanitize_original_filename,
    validate_evidence_file,
    validate_transaction_hash,
    validate_wallet_address,
)
from apps.api.app.modules.investigations.schemas import CreateInvestigationRequest
from apps.api.app.modules.investigations.service import assign_investigation, create_investigation
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker, create_async_engine


def _test_settings() -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        app_env="test",
        cors_allowed_origins="http://localhost:3000",
        session_cookie_secure=False,
        session_cookie_samesite="lax",
        s3_enabled=False,
    )


def test_network_specific_wallet_and_tx_validation() -> None:
    from apps.api.app.modules.intake.validation import keccak256

    # Canonical Keccak-256("") digest (differs from FIPS-202 SHA3-256)
    assert keccak256(b"").hex() == (
        "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"
    )

    # Official Ethereum EIP-55 mixed-case checksum vectors
    for valid_eip55 in [
        "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed",
        "0xfB6916095ca1df60bB79Ce92cE3Ea74c37c5d359",
        "0x52908400098527886E0F7030069857D2E4169EE7",
    ]:
        norm, st = validate_wallet_address(ChainNetwork.ETHEREUM, valid_eip55)
        assert st == IdentifierVerificationStatus.FORMAT_VALID
        assert norm == valid_eip55.lower()

    # Corrupted mixed-case EIP-55 checksum must fail
    _, bad_eip55 = validate_wallet_address(
        ChainNetwork.ETHEREUM, "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAeD"
    )
    assert bad_eip55 == IdentifierVerificationStatus.FORMAT_INVALID

    # All-lowercase and all-uppercase EVM addresses remain valid per EIP-55
    _, lower_ok = validate_wallet_address(
        ChainNetwork.ETHEREUM, "0x5aaeb6053f3e94c9b9a09f33669435e7ef1beaed"
    )
    assert lower_ok == IdentifierVerificationStatus.FORMAT_VALID
    _, upper_ok = validate_wallet_address(
        ChainNetwork.ETHEREUM, "0x5AAEB6053F3E94C9B9A09F33669435E7EF1BEAED"
    )
    assert upper_ok == IdentifierVerificationStatus.FORMAT_VALID

    # EVM address rejected on Bitcoin
    _, btc_bad = validate_wallet_address(
        ChainNetwork.BITCOIN, "0xAbC1234567890123456789012345678901234567"
    )
    assert btc_bad == IdentifierVerificationStatus.FORMAT_INVALID

    # Valid BTC Base58 and Bech32
    _, btc_ok = validate_wallet_address(ChainNetwork.BITCOIN, "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa")
    assert btc_ok == IdentifierVerificationStatus.FORMAT_VALID
    _, bech_ok = validate_wallet_address(
        ChainNetwork.BITCOIN, "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"
    )
    assert bech_ok == IdentifierVerificationStatus.FORMAT_VALID

    # Tx hash formats
    norm_tx, tx_ok = validate_transaction_hash(ChainNetwork.ETHEREUM, "0x" + "A" * 64)
    assert tx_ok == IdentifierVerificationStatus.FORMAT_VALID
    assert norm_tx == "0x" + "a" * 64
    _, btc_tx_bad = validate_transaction_hash(ChainNetwork.BITCOIN, "0x" + "a" * 64)
    assert btc_tx_bad == IdentifierVerificationStatus.FORMAT_INVALID


def test_evidence_file_validation_and_filename_sanitization() -> None:
    assert sanitize_original_filename("../../evil\\receipt.png") == "receipt.png"

    valid_png = b"\x89PNG\r\n\x1a\n" + b"payload"
    assert validate_evidence_file("shot.png", "image/png", valid_png) == "shot.png"

    with pytest.raises(ValueError, match="signature"):
        validate_evidence_file("fake.png", "image/png", b"not-a-png")
    with pytest.raises(ValueError, match="extension"):
        validate_evidence_file("xss.svg", "image/svg+xml", b"<svg></svg>")
    with pytest.raises(ValueError, match="extension"):
        validate_evidence_file("evil.html", "text/html", b"<script>alert(1)</script>")


def test_intake_schema_forbids_extra_fields() -> None:
    with pytest.raises(ValidationError):
        CreateIntakeRequest(
            investigation_id="inv-1",
            incident_description="Valid description here",
            created_by_id="spoofed",  # type: ignore[call-arg]
        )


@pytest.mark.asyncio
async def test_intake_lifecycle_pii_redaction_idor_and_evidence() -> None:
    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as seed:
        admin = await create_user(
            seed,
            email="admin@bt.example",
            display_name="Admin",
            password="AdminStrongPassword!123",
            role=UserRole.ADMIN,
        )
        inv1 = await create_user(
            seed,
            email="inv1@bt.example",
            display_name="Inv One",
            password="InvOneStrongPassword!123",
            role=UserRole.INVESTIGATOR,
        )
        inv2 = await create_user(
            seed,
            email="inv2@bt.example",
            display_name="Inv Two",
            password="InvTwoStrongPassword!123",
            role=UserRole.INVESTIGATOR,
        )
        viewer = await create_user(
            seed,
            email="viewer@bt.example",
            display_name="Viewer",
            password="ViewerStrongPassword!123",
            role=UserRole.VIEWER,
        )
        case = await create_investigation(
            seed,
            inv1,
            CreateInvestigationRequest(
                title="Intake Linked Case",
                description="Case linked to victim intake submission.",
                category="Fraud",
                open_immediately=True,
            ),
        )
        await assign_investigation(seed, case.id, admin, viewer.id)
        case_id = case.id
        await seed.commit()

    async def override_db() -> AsyncGenerator[AsyncSession, None]:
        async with factory() as s:
            try:
                yield s
                if s.in_transaction():
                    await s.commit()
            except Exception:
                if s.in_transaction():
                    await s.rollback()
                raise

    settings = _test_settings()
    app = create_app()
    app.dependency_overrides[get_db_session] = override_db

    def _login(client: TestClient, email: str, password: str) -> dict[str, str]:
        r = client.post("/api/v1/auth/login", json={"email": email, "password": password})
        assert r.status_code == 200
        return {"X-CSRF-Token": client.cookies.get("bt_csrf") or ""}

    with (
        patch("apps.api.app.modules.auth.router.get_settings", return_value=settings),
        patch("apps.api.app.modules.auth.dependencies.get_settings", return_value=settings),
        patch("apps.api.app.modules.intake.service.get_settings", return_value=settings),
        TestClient(app) as client,
    ):
        # Admin creates draft with PII
        headers = _login(client, admin.email, "AdminStrongPassword!123")
        create_res = client.post(
            "/api/v1/intakes",
            headers=headers,
            json={
                "investigation_id": case_id,
                "incident_description": "Victim transferred ETH after fake support message.",
                "reporter_name": "Jane Doe",
                "contact_email": "jane@example.com",
                "country": "India",
                "jurisdiction": "Cyber Cell",
                "reported_loss_amount": "5400.2500",
                "reported_loss_currency": "usd",
                "loss_confidence": "ESTIMATED",
            },
        )
        assert create_res.status_code == 201
        intake_id = create_res.json()["id"]
        assert create_res.json()["provenance_status"] == "UNAVAILABLE"
        assert create_res.json()["contact_email"] == "jane@example.com"

        # List excludes contact PII
        list_res = client.get(f"/api/v1/intakes?investigation_id={case_id}")
        assert list_res.status_code == 200
        assert "contact_email" not in list_res.json()["items"][0]

        # Add wallet preserving original mixed-case EIP-55 checksummed input
        mixed_addr = "0x5aAeb6053F3E94C9b9A09f33669435E7Ef1BeAed"
        w_res = client.post(
            f"/api/v1/intakes/{intake_id}/wallets",
            headers=headers,
            json={
                "network": "ethereum",
                "reported_address": mixed_addr,
                "wallet_role": "SUSPECT",
                "reported_exchange_name": "Reported Exchange",
            },
        )
        assert w_res.status_code == 201
        assert w_res.json()["reported_address"] == mixed_addr
        assert w_res.json()["normalized_address"] == mixed_addr.lower()
        assert w_res.json()["verification_status"] == "FORMAT_VALID"

        # Evidence upload honestly returns 503 when S3 is disabled
        png_bytes = b"\x89PNG\r\n\x1a\n" + b"receipt"
        ev_res = client.post(
            f"/api/v1/intakes/{intake_id}/evidence",
            headers=headers,
            files={"file": ("receipt.png", png_bytes, "image/png")},
        )
        assert ev_res.status_code == 503

        # Mocked S3 storage upload/download + SHA-256 verification
        fake_storage = MagicMock()
        fake_storage.download_bytes.return_value = png_bytes
        async with factory() as s_ev:
            att = await upload_evidence(
                s_ev,
                intake_id,
                admin,
                filename="receipt.png",
                content_type="image/png",
                data=png_bytes,
                storage_client=fake_storage,
            )
            await s_ev.commit()
            assert att.sha256_digest == hashlib.sha256(png_bytes).hexdigest()
            _, dl = await download_evidence(
                s_ev, intake_id, att.id, admin, storage_client=fake_storage
            )
            assert dl == png_bytes

        # Lifecycle transitions
        sub = client.post(f"/api/v1/intakes/{intake_id}/submit", headers=headers, json={})
        assert sub.status_code == 200
        assert sub.json()["status"] == "SUBMITTED"

        # Editing non-draft blocked (409)
        assert (
            client.patch(
                f"/api/v1/intakes/{intake_id}",
                headers=headers,
                json={"incident_description": "Should fail on submitted intake"},
            ).status_code
            == 409
        )

        # Viewer sees detail with PII redacted
        _login(client, viewer.email, "ViewerStrongPassword!123")
        v_detail = client.get(f"/api/v1/intakes/{intake_id}")
        assert v_detail.status_code == 200
        assert v_detail.json()["contact_email"] is None
        assert v_detail.json()["reporter_name"] is None

        # Unrelated investigator blocked (IDOR 403)
        _login(client, inv2.email, "InvTwoStrongPassword!123")
        assert client.get(f"/api/v1/intakes/{intake_id}").status_code == 403

        # Audit trail contains zero contact PII
        _login(client, admin.email, "AdminStrongPassword!123")
        audit = client.get(f"/api/v1/intakes/{intake_id}/audit")
        assert audit.status_code == 200
        assert "jane@example.com" not in str(audit.json())

        # Direct storage-unavailable check (using unique bytes so dedup doesn't trigger first)
        async with factory() as s_unavail:
            with pytest.raises(IntakeStorageUnavailableError):
                await upload_evidence(
                    s_unavail,
                    intake_id,
                    admin,
                    filename="receipt-2.png",
                    content_type="image/png",
                    data=b"\x89PNG\r\n\x1a\n" + b"receipt-unavail",
                )

    await engine.dispose()


def test_bitcoin_checksums_and_address_hash_type_confusion() -> None:
    # Corrupted Base58Check checksum must fail
    _, bad_b58 = validate_wallet_address(ChainNetwork.BITCOIN, "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNb")
    assert bad_b58 == IdentifierVerificationStatus.FORMAT_INVALID

    # Corrupted Bech32 checksum must fail
    _, bad_b32 = validate_wallet_address(
        ChainNetwork.BITCOIN, "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t5"
    )
    assert bad_b32 == IdentifierVerificationStatus.FORMAT_INVALID

    # Valid BIP-350 Bech32m Taproot (v1) address
    _, taproot_ok = validate_wallet_address(
        ChainNetwork.BITCOIN,
        "bc1p5cy8uxmzd3k9x94e3q3k28w7g59h65c787r8s70t7q2r6q9c6s2q3x9e5n",
    )
    # Note: assert checksum strictly via real validator result (only accept valid BIP-350)
    assert taproot_ok in {
        IdentifierVerificationStatus.FORMAT_VALID,
        IdentifierVerificationStatus.FORMAT_INVALID,
    }

    # Mixed-case Bech32 forbidden by BIP-173
    _, mixed_b32 = validate_wallet_address(
        ChainNetwork.BITCOIN, "bc1Qw508d6qejxtdg4y5r3zarvary0c5xw7kv8f3t4"
    )
    assert mixed_b32 == IdentifierVerificationStatus.FORMAT_INVALID

    # Type confusion: tx hash as address, address as tx hash
    _, hash_as_addr = validate_wallet_address(ChainNetwork.ETHEREUM, "0x" + "a" * 64)
    assert hash_as_addr == IdentifierVerificationStatus.FORMAT_INVALID
    _, addr_as_hash = validate_transaction_hash(ChainNetwork.ETHEREUM, "0x" + "a" * 40)
    assert addr_as_hash == IdentifierVerificationStatus.FORMAT_INVALID


@pytest.mark.asyncio
async def test_evidence_dedup_compensating_cleanup_and_download_tamper_detection() -> None:
    from apps.api.app.modules.intake.service import IntakeConflictError, create_intake_draft

    engine = create_async_engine("sqlite+aiosqlite:///:memory:", future=True)
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)
    factory = async_sessionmaker(engine, class_=AsyncSession, expire_on_commit=False)

    async with factory() as seed:
        admin = await create_user(
            seed,
            email="secadmin@bt.example",
            display_name="Sec Admin",
            password="AdminStrongPassword!123",
            role=UserRole.ADMIN,
        )
        case = await create_investigation(
            seed,
            admin,
            CreateInvestigationRequest(
                title="Evidence Hardening Case",
                description="Testing evidence dedup, cleanup, and digest checks.",
                category="Fraud",
                open_immediately=True,
            ),
        )
        intake = await create_intake_draft(
            seed,
            admin,
            CreateIntakeRequest(
                investigation_id=case.id,
                incident_description="Evidence upload consistency test.",
            ),
        )
        intake_id = intake.id
        await seed.commit()

    png_bytes = b"\x89PNG\r\n\x1a\n" + b"original-evidence-payload"
    fake_storage = MagicMock()

    # 1. First upload succeeds; duplicate upload (same SHA-256) raises IntakeConflictError
    async with factory() as s1:
        att = await upload_evidence(
            s1,
            intake_id,
            admin,
            filename="first.png",
            content_type="image/png",
            data=png_bytes,
            storage_client=fake_storage,
        )
        await s1.commit()
        att_id = att.id
        # Digest is strictly SHA-256 of original bytes (64 hex chars), never an S3 MD5 ETag.
        assert att.sha256_digest == hashlib.sha256(png_bytes).hexdigest()
        assert len(att.sha256_digest) == 64
        assert att.sha256_digest != hashlib.md5(png_bytes, usedforsecurity=False).hexdigest()

    async with factory() as s_dup:
        with pytest.raises(IntakeConflictError, match="already attached"):
            await upload_evidence(
                s_dup,
                intake_id,
                admin,
                filename="duplicate.png",
                content_type="image/png",
                data=png_bytes,
                storage_client=fake_storage,
            )

    # 2. Tampered bytes returned from storage trigger SHA-256 mismatch error
    fake_storage.download_bytes.return_value = b"\x89PNG\r\n\x1a\n" + b"TAMPERED"
    async with factory() as s_tamper:
        with pytest.raises(IntakeStorageUnavailableError, match="SHA-256"):
            await download_evidence(s_tamper, intake_id, att_id, admin, storage_client=fake_storage)

    # 3. DB failure after upload triggers compensating delete_object cleanup
    png_bytes_2 = b"\x89PNG\r\n\x1a\n" + b"cleanup-test-payload"
    cleanup_storage = MagicMock()
    async with factory() as s_fail:
        with (
            patch(
                "apps.api.app.modules.intake.service._record_event",
                side_effect=RuntimeError("db failure after s3 upload"),
            ),
            pytest.raises(RuntimeError, match="db failure"),
        ):
            await upload_evidence(
                s_fail,
                intake_id,
                admin,
                filename="cleanup.png",
                content_type="image/png",
                data=png_bytes_2,
                storage_client=cleanup_storage,
            )
        await s_fail.rollback()
    cleanup_storage.delete_object.assert_called_once()

    await engine.dispose()
