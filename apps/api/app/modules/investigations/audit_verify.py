"""Read-only cryptographic audit-chain verification service."""

from dataclasses import dataclass
from datetime import UTC

from apps.api.app.modules.investigations.models import Investigation, InvestigationAuditEvent
from services.evidence.audit_chain import (
    GENESIS_HASH,
    ChainedAuditEvent,
    ChainVerificationResult,
    verify_chain,
)
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession


@dataclass(frozen=True)
class InvestigationChainReport:
    """Read-only verification summary for a single investigation's audit log."""

    investigation_id: str
    valid: bool
    chained_event_count: int
    legacy_unchained_count: int
    tip_hash: str
    failure_index: int | None = None
    reason: str | None = None


def _row_to_chained_event(row: InvestigationAuditEvent) -> ChainedAuditEvent:
    ts = row.created_at
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    return ChainedAuditEvent(
        seq=int(row.chain_seq if row.chain_seq is not None else -1),
        event_id=row.id,
        investigation_id=row.investigation_id,
        event_type=row.event_type,
        actor_id=row.actor_id,
        metadata=dict(row.metadata_json or {}),
        created_at=ts.isoformat(),
        prev_hash=row.prev_hash or "",
        event_hash=row.event_hash or "",
    )


async def verify_investigation_audit_chain(
    session: AsyncSession,
    investigation_id: str,
) -> InvestigationChainReport:
    """Strictly read-only verification of one investigation's audit hash chain."""
    res = await session.execute(
        select(InvestigationAuditEvent)
        .where(InvestigationAuditEvent.investigation_id == investigation_id)
        .order_by(
            InvestigationAuditEvent.chain_seq.asc().nulls_first(),
            InvestigationAuditEvent.created_at.asc(),
        )
    )
    rows = res.scalars().all()
    if not rows:
        return InvestigationChainReport(
            investigation_id=investigation_id,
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
            return InvestigationChainReport(
                investigation_id=investigation_id,
                valid=False,
                chained_event_count=len(chained),
                legacy_unchained_count=legacy_count,
                tip_hash=chained[-1].event_hash if chained else GENESIS_HASH,
                failure_index=len(chained),
                reason="Partially populated hash-chain columns detected.",
            )
        else:
            chained.append(_row_to_chained_event(row))

    result: ChainVerificationResult = verify_chain(chained)
    return InvestigationChainReport(
        investigation_id=investigation_id,
        valid=result.valid,
        chained_event_count=result.event_count,
        legacy_unchained_count=legacy_count,
        tip_hash=result.tip_hash,
        failure_index=result.failure_index,
        reason=result.reason,
    )


async def verify_all_investigation_audit_chains(
    session: AsyncSession,
) -> list[InvestigationChainReport]:
    """Strictly read-only system-wide verification across all investigations."""
    res = await session.execute(select(Investigation.id).order_by(Investigation.created_at.asc()))
    inv_ids = list(res.scalars().all())
    reports: list[InvestigationChainReport] = []
    for inv_id in inv_ids:
        reports.append(await verify_investigation_audit_chain(session, inv_id))
    return reports
