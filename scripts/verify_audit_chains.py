"""Read-only CLI to verify SHA-256 investigation and victim-intake audit chains and checkpoints.

Usage:
    # Verify all investigation chains in PostgreSQL (read-only)
    uv run python scripts/verify_audit_chains.py

    # Verify a single investigation chain
    uv run python scripts/verify_audit_chains.py --investigation-id <uuid>

    # Export a signed investigation checkpoint (requires AUDIT_CHECKPOINT_SIGNING_KEY >=32 chars)
    uv run python scripts/verify_audit_chains.py --investigation-id <uuid> \\
        --export-checkpoint path/to/checkpoint.json

    # Verify a live DB investigation chain against an independently retained checkpoint file
    uv run python scripts/verify_audit_chains.py --investigation-id <uuid> \\
        --verify-checkpoint path/to/checkpoint.json

    # Verify all victim-intake chains in PostgreSQL (read-only)
    uv run python scripts/verify_audit_chains.py --all-intakes

    # Verify a single victim-intake chain
    uv run python scripts/verify_audit_chains.py --intake-id <uuid>

    # Export a signed victim-intake checkpoint (no overwrite)
    uv run python scripts/verify_audit_chains.py --intake-id <uuid> \\
        --export-checkpoint path/to/intake_checkpoint.json

    # Verify a live DB victim-intake chain against an independently retained checkpoint file
    uv run python scripts/verify_audit_chains.py --intake-id <uuid> \\
        --verify-checkpoint path/to/intake_checkpoint.json

Environment variables for checkpoint export/verification:
- AUDIT_CHECKPOINT_SIGNING_KEY: HMAC-SHA256 secret (>= 32 characters, never logged).
- AUDIT_CHECKPOINT_KEY_ID: Key identifier (default: "default-hmac-v1").

Security notes:
- Uses symmetric HMAC-SHA256 (NOT asymmetric public-key Ed25519). Third-party
  auditors cannot verify checkpoints without possessing the shared secret.
- Intake checkpoints bind strictly to `intake:<intake_id>` and cannot be swapped
  with another intake submission or with an investigation checkpoint.
- Signing keys are read strictly from environment variables (never hardcoded,
  never stored in PostgreSQL).
- Refuses to silently overwrite an existing checkpoint file on export.
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path
from typing import Any

_REPO_ROOT = str(Path(__file__).resolve().parent.parent)
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from apps.api.app.core.config import get_settings  # noqa: E402
from apps.api.app.db.session import db_manager  # noqa: E402
from apps.api.app.modules.intake.audit_verify import (  # noqa: E402
    row_to_intake_chained_event,
    verify_all_intake_audit_chains,
    verify_intake_audit_chain,
)
from apps.api.app.modules.intake.models import IntakeProcessingEvent  # noqa: E402
from apps.api.app.modules.investigations.audit_verify import (  # noqa: E402
    verify_all_investigation_audit_chains,
    verify_investigation_audit_chain,
)
from apps.api.app.modules.investigations.models import InvestigationAuditEvent  # noqa: E402
from services.evidence.audit_chain import (  # noqa: E402
    CANONICAL_VERSION,
    ChainedAuditEvent,
    SignedAuditCheckpoint,
    create_signed_checkpoint,
    verify_checkpoint,
)
from sqlalchemy import select  # noqa: E402

_REQUIRED_CHECKPOINT_STR_FIELDS = (
    "investigation_id",
    "tip_hash",
    "created_at",
    "key_id",
    "algorithm",
    "signature",
)
_REQUIRED_CHECKPOINT_INT_FIELDS = ("event_count", "tip_seq")


def _load_signing_key() -> tuple[str, bytes]:
    raw_key = os.environ.get("AUDIT_CHECKPOINT_SIGNING_KEY", "").strip()
    if len(raw_key) < 32:
        raise ValueError(
            "AUDIT_CHECKPOINT_SIGNING_KEY must be set in environment (>= 32 characters)."
        )
    key_id = os.environ.get("AUDIT_CHECKPOINT_KEY_ID", "default-hmac-v1").strip()
    return key_id, raw_key.encode("utf-8")


def _load_checkpoint_file(path: str) -> SignedAuditCheckpoint:
    """Safely load and structurally validate a signed checkpoint JSON file."""
    raw: Any = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Checkpoint file must contain a JSON object.")

    for field in _REQUIRED_CHECKPOINT_STR_FIELDS:
        val = raw.get(field)
        if not isinstance(val, str) or not val:
            raise ValueError(f"Checkpoint missing or invalid string field: {field}")

    for field in _REQUIRED_CHECKPOINT_INT_FIELDS:
        val = raw.get(field)
        if isinstance(val, bool) or not isinstance(val, int):
            raise ValueError(f"Checkpoint missing or invalid integer field: {field}")

    canonical_version = raw.get("canonical_version", CANONICAL_VERSION)
    if not isinstance(canonical_version, str) or not canonical_version:
        raise ValueError("Checkpoint missing or invalid string field: canonical_version")

    return SignedAuditCheckpoint(
        investigation_id=raw["investigation_id"],
        event_count=raw["event_count"],
        tip_seq=raw["tip_seq"],
        tip_hash=raw["tip_hash"],
        created_at=raw["created_at"],
        key_id=raw["key_id"],
        algorithm=raw["algorithm"],
        signature=raw["signature"],
        canonical_version=canonical_version,
    )


async def _load_chained_events(session: object, investigation_id: str) -> list[ChainedAuditEvent]:
    from datetime import UTC

    from sqlalchemy.ext.asyncio import AsyncSession

    assert isinstance(session, AsyncSession)
    res = await session.execute(
        select(InvestigationAuditEvent)
        .where(
            InvestigationAuditEvent.investigation_id == investigation_id,
            InvestigationAuditEvent.chain_seq.is_not(None),
        )
        .order_by(InvestigationAuditEvent.chain_seq.asc())
    )
    events: list[ChainedAuditEvent] = []
    for row in res.scalars().all():
        ts = row.created_at
        if ts.tzinfo is None:
            ts = ts.replace(tzinfo=UTC)
        events.append(
            ChainedAuditEvent(
                seq=int(row.chain_seq or 0),
                event_id=row.id,
                investigation_id=row.investigation_id,
                event_type=row.event_type,
                actor_id=row.actor_id,
                metadata=dict(row.metadata_json or {}),
                created_at=ts.isoformat(),
                prev_hash=row.prev_hash or "",
                event_hash=row.event_hash or "",
            )
        )
    return events


async def _load_intake_chained_events(session: object, intake_id: str) -> list[ChainedAuditEvent]:
    from sqlalchemy.ext.asyncio import AsyncSession

    assert isinstance(session, AsyncSession)
    res = await session.execute(
        select(IntakeProcessingEvent)
        .where(
            IntakeProcessingEvent.intake_id == intake_id,
            IntakeProcessingEvent.chain_seq.is_not(None),
        )
        .order_by(IntakeProcessingEvent.chain_seq.asc())
    )
    return [row_to_intake_chained_event(row) for row in res.scalars().all()]


async def _run(
    investigation_id: str | None,
    intake_id: str | None,
    all_intakes: bool,
    export_path: str | None,
    verify_path: str | None,
) -> int:
    if investigation_id and intake_id:
        print("ERROR: --investigation-id and --intake-id are mutually exclusive.")
        return 1
    if all_intakes and (investigation_id or intake_id or export_path or verify_path):
        print(
            "ERROR: --all-intakes cannot be combined with "
            "--investigation-id, --intake-id, --export-checkpoint, or --verify-checkpoint."
        )
        return 1
    if export_path and verify_path:
        print("ERROR: --export-checkpoint and --verify-checkpoint are mutually exclusive.")
        return 1

    is_intake = intake_id is not None
    entity_label = "intake" if is_intake else "investigation"
    entity_id = intake_id if is_intake else investigation_id
    scope_id = f"intake:{intake_id}" if intake_id else investigation_id

    if (export_path or verify_path) and not entity_id:
        print(
            "ERROR: --export-checkpoint / --verify-checkpoint requires "
            "--investigation-id or --intake-id."
        )
        return 1

    settings = get_settings()
    db_manager.initialize(settings)
    try:
        async for session in db_manager.session():
            if export_path:
                assert entity_id is not None and scope_id is not None
                target = Path(export_path)
                if target.exists():
                    print(f"ERROR: Refusing to overwrite existing checkpoint file: {target}")
                    return 1
                try:
                    key_id, secret = _load_signing_key()
                except ValueError as exc:
                    print(f"ERROR: {exc}")
                    return 1
                if is_intake:
                    events = await _load_intake_chained_events(session, entity_id)
                else:
                    events = await _load_chained_events(session, entity_id)
                try:
                    cp = create_signed_checkpoint(
                        scope_id,
                        events,
                        key_id=key_id,
                        secret_key=secret,
                    )
                except ValueError as exc:
                    print(f"[EXPORT FAILED] {entity_label}={entity_id} reason={exc}")
                    return 1
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_text(
                    json.dumps(cp.__dict__, indent=2, sort_keys=True),
                    encoding="utf-8",
                )
                print(
                    f"[EXPORTED] {entity_label}={entity_id} events={cp.event_count} "
                    f"tip={cp.tip_hash[:16]}... key_id={cp.key_id} path={target}"
                )
                return 0

            if verify_path:
                assert entity_id is not None and scope_id is not None
                try:
                    key_id, secret = _load_signing_key()
                except ValueError as exc:
                    print(f"ERROR: {exc}")
                    return 1
                try:
                    cp = _load_checkpoint_file(verify_path)
                except (OSError, json.JSONDecodeError, TypeError, ValueError) as exc:
                    print(f"[CHECKPOINT FAILED] {entity_label}={entity_id} reason={exc}")
                    return 1
                if cp.investigation_id != scope_id:
                    print(
                        f"[CHECKPOINT FAILED] {entity_label}={entity_id} "
                        "reason=Checkpoint identifier scope mismatch."
                    )
                    return 1
                if is_intake:
                    intake_report = await verify_intake_audit_chain(session, entity_id)
                    if not intake_report.valid:
                        print(f"[INVALID CHAIN] intake={entity_id} reason={intake_report.reason}")
                        return 1
                    tip_hash = intake_report.tip_hash
                    event_count = intake_report.chained_event_count
                else:
                    inv_report = await verify_investigation_audit_chain(session, entity_id)
                    if not inv_report.valid:
                        print(
                            f"[INVALID CHAIN] investigation={entity_id} reason={inv_report.reason}"
                        )
                        return 1
                    tip_hash = inv_report.tip_hash
                    event_count = inv_report.chained_event_count
                ok, detail = verify_checkpoint(
                    cp,
                    {key_id: secret},
                    expected_tip_hash=tip_hash,
                    expected_event_count=event_count,
                )
                if not ok:
                    print(f"[CHECKPOINT FAILED] {entity_label}={entity_id} reason={detail}")
                    return 1
                print(
                    f"[CHECKPOINT VERIFIED] {entity_label}={entity_id} "
                    f"events={event_count} tip={tip_hash[:16]}..."
                )
                return 0

            if all_intakes:
                intake_reports = await verify_all_intake_audit_chains(session)
                break
            if is_intake:
                assert entity_id is not None
                intake_reports = [await verify_intake_audit_chain(session, entity_id)]
                break
            if investigation_id:
                inv_reports = [await verify_investigation_audit_chain(session, investigation_id)]
            else:
                inv_reports = await verify_all_investigation_audit_chains(session)
            break
    finally:
        await db_manager.dispose()

    if all_intakes or is_intake:
        if not intake_reports:
            print("OK: No victim intakes found (0 chains inspected).")
            return 0
        failures = 0
        for ir in intake_reports:
            status = "VALID" if ir.valid else "INVALID"
            print(
                f"[{status}] intake={ir.intake_id} "
                f"chained={ir.chained_event_count} legacy={ir.legacy_unchained_count} "
                f"tip={ir.tip_hash[:16]}..." + (f" reason={ir.reason}" if ir.reason else "")
            )
            if not ir.valid:
                failures += 1
        print(
            f"Summary: {len(intake_reports) - failures}/{len(intake_reports)} valid, "
            f"{failures} invalid."
        )
        return 1 if failures else 0

    if not inv_reports:
        print("OK: No investigations found (0 chains inspected).")
        return 0

    failures = 0
    for r in inv_reports:
        status = "VALID" if r.valid else "INVALID"
        print(
            f"[{status}] investigation={r.investigation_id} "
            f"chained={r.chained_event_count} legacy={r.legacy_unchained_count} "
            f"tip={r.tip_hash[:16]}..." + (f" reason={r.reason}" if r.reason else "")
        )
        if not r.valid:
            failures += 1

    print(f"Summary: {len(inv_reports) - failures}/{len(inv_reports)} valid, {failures} invalid.")
    return 1 if failures else 0


def main() -> int:
    if sys.platform == "win32":
        asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
    parser = argparse.ArgumentParser(
        description="Verify investigation and victim-intake audit hash chains."
    )
    parser.add_argument("--investigation-id", default=None, help="Verify a single investigation.")
    parser.add_argument("--intake-id", default=None, help="Verify a single victim intake.")
    parser.add_argument(
        "--all-intakes",
        action="store_true",
        help="Verify all victim-intake audit chains in PostgreSQL (read-only).",
    )
    parser.add_argument(
        "--export-checkpoint",
        default=None,
        help="Write a signed JSON checkpoint for the specified entity (no overwrite).",
    )
    parser.add_argument(
        "--verify-checkpoint",
        default=None,
        help="Verify the live DB chain against a retained signed checkpoint JSON file.",
    )
    args = parser.parse_args()
    return asyncio.run(
        _run(
            args.investigation_id,
            args.intake_id,
            args.all_intakes,
            args.export_checkpoint,
            args.verify_checkpoint,
        )
    )


if __name__ == "__main__":
    raise SystemExit(main())
