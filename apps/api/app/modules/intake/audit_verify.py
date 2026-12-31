"""Read-only cryptographic audit-chain verification for victim intake events.

Uses the exact same canonical SHA-256 chain model as investigations while keeping
intake chains strictly scoped per `intake_id` (separate from investigation chains).
"""

from dataclasses import dataclass
from datetime import UTC

from apps.api.app.modules.intake.models import IntakeProcessingEvent, VictimIntakeSubmission
from services.evidence.audit_chain import (
    GENESIS_HASH,
    ChainedAuditEvent,
    ChainVerificationResult,
    verify_chain,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class IntakeChainReport:
    """Read-only verification summary for a single victim intake's audit log."""

    intake_id: str
    valid: bool
    chained_event_count: int
    legacy_unchained_count: int
    tip_hash: str
    failure_index: int | None = None
    reason: str | None = None


def row_to_intake_chained_event(row: IntakeProcessingEvent) -> ChainedAuditEvent:
    ts = row.created_at
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ChainedAuditEvent(
        seq=int(row.chain_seq if row.chain_seq is not None else -1),
        event_id=row.id,
        # Bind chain scope strictly to intake_id (never mix with investigation_id).
        investigation_id=f"intake:{row.intake_id}",
        event_type=row.event_type,
        actor_id=row.actor_id,
        metadata=dict(row.metadata_json or {}),
        created_at=ts.isoformat(),
        prev_hash=row.prev_hash or "",
        event_hash=row.event_hash or "",
    )


def compute_intake_audit_statuses(events: list[IntakeProcessingEvent]) -> dict[str, str]:
    """Compute honest per-event internal chain verification status."""
    statuses: dict[str, str] = {}
    chained_rows: list[IntakeProcessingEvent] = []
    chained_items: list[ChainedAuditEvent] = []

    for e in sorted(
        events,
        key=lambda r: (r.chain_seq is None, r.chain_seq if r.chain_seq is not None else 0, r.id),
    ):
        if e.chain_seq is None and e.prev_hash is None and e.event_hash is None:
            statuses[e.id] = "LEGACY_UNCHAINED"
        elif e.chain_seq is None or e.prev_hash is None or e.event_hash is None:
            statuses[e.id] = "INVALID"
        else:
            chained_rows.append(e)
            chained_items.append(row_to_intake_chained_event(e))

    if chained_items:
        verification = verify_chain(chained_items)
        if verification.valid:
            for r in chained_rows:
                statuses[r.id] = "CHAINED_VERIFIED"
        else:
            fail_idx = verification.failure_index if verification.failure_index is not None else 0
            for idx, r in enumerate(chained_rows):
                statuses[r.id] = "CHAINED_VERIFIED" if idx < fail_idx else "INVALID"
    return statuses


async def verify_intake_audit_chain(
    session: AsyncSession,
    intake_id: str,
) -> IntakeChainReport:
    """Strictly read-only verification of one intake submission's audit chain."""
    res = await session.execute(
        select(IntakeProcessingEvent)
        .where(IntakeProcessingEvent.intake_id == intake_id)
        .order_by(
            IntakeProcessingEvent.chain_seq.asc().nulls_first(),
            IntakeProcessingEvent.created_at.asc(),
        )
    )
    rows = res.scalars().all()
    if not rows:
        return IntakeChainReport(
            intake_id=intake_id,
            valid=True,
            chained_event_count=0,
            legacy_unchained_count=0,
            tip_hash=GENESIS_HASH,
        )

    legacy_count = 0
    chained: list[ChainedAuditEvent] = []
    for row in rows:
        if row.chain_seq is None and row.prev_hash is None and row.event_hash is None:
            legacy_count += 1
        elif row.chain_seq is None or row.prev_hash is None or row.event_hash is None:
            return IntakeChainReport(
                intake_id=intake_id,
                valid=False,
                chained_event_count=len(chained),
                legacy_unchained_count=legacy_count,
                tip_hash=chained[-1].event_hash if chained else GENESIS_HASH,
                failure_index=len(chained),
                reason="Partially populated hash-chain columns detected.",
            )
        else:
            chained.append(row_to_intake_chained_event(row))

    result: ChainVerificationResult = verify_chain(chained)
    return IntakeChainReport(
        intake_id=intake_id,
        valid=result.valid,
        chained_event_count=result.event_count,
        legacy_unchained_count=legacy_count,
        tip_hash=result.tip_hash,
        failure_index=result.failure_index,
        reason=result.reason,
    )


async def verify_all_intake_audit_chains(
    session: AsyncSession,
) -> list[IntakeChainReport]:
    """Strictly read-only verification across all victim intake submissions."""
    res = await session.execute(
        select(VictimIntakeSubmission.id).order_by(VictimIntakeSubmission.created_at.asc())
    )
    intake_ids = list(res.scalars().all())
    reports: list[IntakeChainReport] = []
    for intake_id in intake_ids:
        reports.append(await verify_intake_audit_chain(session, intake_id))
    return reports
