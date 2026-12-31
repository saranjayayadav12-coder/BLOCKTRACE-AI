"""Business logic and data access for Investigation Management.

Visibility policy (enforced strictly server-side):
- ADMIN (`investigations:read_all`): can view all investigations.
- INVESTIGATOR: can view investigations they created OR are assigned to.
- ANALYST / VIEWER: can view investigations assigned to them only.

All mutations emit append-only InvestigationAuditEvent records inside the same
database transaction.
"""

import math
import secrets
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from apps.api.app.modules.auth.models import AccountStatus, User
from apps.api.app.modules.auth.permissions import Permission, has_permission
from apps.api.app.modules.investigations.audit_verify import _row_to_chained_event
from apps.api.app.modules.investigations.lifecycle import (
    InvestigationEventType,
    InvestigationPriority,
    InvestigationSeverity,
    InvestigationStatus,
    allowed_next_statuses,
    can_transition,
)
from apps.api.app.modules.investigations.models import (
    Investigation,
    InvestigationAuditEvent,
)
from apps.api.app.modules.investigations.schemas import (
    CreateInvestigationRequest,
    EvidenceSummary,
    InvestigationAuditEventResponse,
    InvestigationListItem,
    InvestigationListResponse,
    InvestigationResponse,
    UpdateInvestigationRequest,
    UserSummary,
)
from services.evidence.audit_chain import (
    GENESIS_HASH,
    ChainedAuditEvent,
    compute_event_hash,
    verify_chain,
)
from sqlalchemy import asc, desc, func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession


class InvestigationError(Exception):
    """Base domain exception for investigation operations."""


class InvestigationNotFoundError(InvestigationError):
    """Raised when an investigation does not exist."""


class InvestigationForbiddenError(InvestigationError):
    """Raised when a user lacks visibility or permission for an investigation."""


class InvestigationConflictError(InvestigationError):
    """Raised on invalid lifecycle transitions, closed-case edits, or stale version."""


class InvalidAssigneeError(InvestigationError):
    """Raised when target assignee does not exist or is inactive."""


_SORT_COLUMNS = {
    "created_at": Investigation.created_at,
    "updated_at": Investigation.updated_at,
    "title": Investigation.title,
    "reference_id": Investigation.reference_id,
    "severity": Investigation.severity,
    "priority": Investigation.priority,
    "status": Investigation.status,
}


def generate_reference_id() -> str:
    """Generate a unique public investigation reference, e.g. BT-2026-A1B2C3."""
    year = datetime.now(tz=UTC).year
    return f"BT-{year}-{secrets.token_hex(3).upper()}"


def can_view_investigation(user: User, investigation: Investigation) -> bool:
    """Centralized visibility check preventing IDOR across investigators."""
    if has_permission(user.role, Permission.INVESTIGATIONS_READ_ALL):
        return True
    if investigation.assigned_to_id == user.id:
        return True
    return investigation.created_by_id == user.id


def can_modify_investigation(user: User, investigation: Investigation) -> bool:
    """Check whether the user may edit or transition an investigation."""
    if not has_permission(user.role, Permission.INVESTIGATIONS_WRITE):
        return False
    return can_view_investigation(user, investigation)


def _format_decimal(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value, "f")


async def _load_users_map(session: AsyncSession, user_ids: set[str]) -> dict[str, UserSummary]:
    if not user_ids:
        return {}
    result = await session.execute(select(User).where(User.id.in_(user_ids)))
    return {u.id: UserSummary.model_validate(u) for u in result.scalars().all()}


async def _atomic_versioned_update(
    session: AsyncSession,
    *,
    investigation_id: str,
    expected_version: int,
    values: dict[str, Any],
) -> None:
    """Apply an atomic compare-and-swap update guarding against concurrent overwrites."""
    now = datetime.now(tz=UTC)
    stmt = (
        update(Investigation)
        .where(Investigation.id == investigation_id, Investigation.version == expected_version)
        .values(**values, version=expected_version + 1, updated_at=now)
    )
    result = await session.execute(stmt)
    if (result.rowcount or 0) != 1:  # type: ignore[attr-defined]
        raise InvestigationConflictError(
            "Investigation was modified by another request. Refresh and try again."
        )
    await session.flush()


async def _reload_investigation(
    session: AsyncSession,
    investigation_id: str,
) -> Investigation:
    result = await session.execute(
        select(Investigation)
        .where(Investigation.id == investigation_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def _record_event(
    session: AsyncSession,
    *,
    investigation_id: str,
    actor_id: str,
    event_type: InvestigationEventType,
    metadata: dict[str, Any],
) -> InvestigationAuditEvent:
    """Append a cryptographically hash-chained audit event within the caller's transaction.

    On PostgreSQL, acquires a transaction-scoped per-investigation advisory lock
    (`pg_advisory_xact_lock(hashtextextended(:inv_id, 0))`) so concurrent writes to
    the same investigation serialize cleanly without forking the chain, while writes
    across different investigations proceed in parallel.
    """
    bind = session.get_bind()
    if bind is not None and bind.dialect.name == "postgresql":
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:inv_id, 0))"),
            {"inv_id": investigation_id},
        )

    last_res = await session.execute(
        select(InvestigationAuditEvent.chain_seq, InvestigationAuditEvent.event_hash)
        .where(
            InvestigationAuditEvent.investigation_id == investigation_id,
            InvestigationAuditEvent.chain_seq.is_not(None),
        )
        .order_by(InvestigationAuditEvent.chain_seq.desc())
        .limit(1)
    )
    last_row = last_res.first()
    if last_row is None or last_row[0] is None or last_row[1] is None:
        next_seq = 0
        prev_hash = GENESIS_HASH
    else:
        next_seq = int(last_row[0]) + 1
        prev_hash = str(last_row[1])

    event_id = str(uuid4())
    created_at = datetime.now(tz=UTC)
    core_payload: dict[str, Any] = {
        "seq": next_seq,
        "event_id": event_id,
        "investigation_id": investigation_id,
        "event_type": event_type.value,
        "actor_id": actor_id,
        "metadata": dict(metadata),
        "created_at": created_at.isoformat(),
    }
    event_hash = compute_event_hash(prev_hash, core_payload)

    event = InvestigationAuditEvent(
        id=event_id,
        investigation_id=investigation_id,
        actor_id=actor_id,
        event_type=event_type.value,
        metadata_json=dict(metadata),
        created_at=created_at,
        chain_seq=next_seq,
        prev_hash=prev_hash,
        event_hash=event_hash,
    )
    session.add(event)
    await session.flush()
    return event


async def serialize_investigation(
    session: AsyncSession,
    investigation: Investigation,
) -> InvestigationResponse:
    """Serialize an Investigation ORM row with creator/assignee summaries."""
    ids = {investigation.created_by_id}
    if investigation.assigned_to_id:
        ids.add(investigation.assigned_to_id)
    users_map = await _load_users_map(session, ids)
    creator = users_map[investigation.created_by_id]
    assignee = users_map.get(investigation.assigned_to_id) if investigation.assigned_to_id else None

    return InvestigationResponse(
        id=investigation.id,
        reference_id=investigation.reference_id,
        title=investigation.title,
        description=investigation.description,
        category=investigation.category,
        fraud_typology=investigation.fraud_typology,
        severity=InvestigationSeverity(investigation.severity),
        priority=InvestigationPriority(investigation.priority),
        status=InvestigationStatus(investigation.status),
        created_by=creator,
        assigned_to=assignee,
        opened_at=investigation.opened_at,
        closed_at=investigation.closed_at,
        closure_reason=investigation.closure_reason,
        victim_reference=investigation.victim_reference,
        incident_date=investigation.incident_date,
        incident_description=investigation.incident_description,
        reported_loss_amount=_format_decimal(investigation.reported_loss_amount),
        reported_loss_currency=investigation.reported_loss_currency,
        reporting_channel=investigation.reporting_channel,
        version=investigation.version,
        created_at=investigation.created_at,
        updated_at=investigation.updated_at,
        allowed_next_statuses=allowed_next_statuses(investigation.status),
        # Evidence/wallet/transaction modules are not yet implemented; return null honestly.
        evidence_summary=EvidenceSummary(
            evidence_count=None,
            wallet_count=None,
            transaction_count=None,
        ),
    )


async def get_investigation_or_raise(
    session: AsyncSession,
    investigation_id: str,
    actor: User,
) -> Investigation:
    """Fetch an investigation by ID and enforce server-side visibility rules."""
    result = await session.execute(
        select(Investigation).where(Investigation.id == investigation_id)
    )
    investigation = result.scalar_one_or_none()
    if investigation is None:
        raise InvestigationNotFoundError("Investigation not found.")
    if not can_view_investigation(actor, investigation):
        raise InvestigationForbiddenError("You do not have access to this investigation.")
    return investigation


async def create_investigation(
    session: AsyncSession,
    actor: User,
    payload: CreateInvestigationRequest,
) -> Investigation:
    """Create a new persisted investigation and record CREATED audit event."""
    if payload.reported_loss_amount is not None and not payload.reported_loss_currency:
        raise InvestigationError("reported_loss_currency is required when an amount is provided.")

    now = datetime.now(tz=UTC)
    initial_status = (
        InvestigationStatus.OPEN if payload.open_immediately else InvestigationStatus.DRAFT
    )
    reference_id = generate_reference_id()

    investigation = Investigation(
        reference_id=reference_id,
        title=payload.title.strip(),
        description=payload.description.strip(),
        category=payload.category.strip(),
        fraud_typology=payload.fraud_typology.strip() if payload.fraud_typology else None,
        severity=payload.severity.value,
        priority=payload.priority.value,
        status=initial_status.value,
        created_by_id=actor.id,
        assigned_to_id=actor.id,
        opened_at=now if initial_status == InvestigationStatus.OPEN else None,
        victim_reference=payload.victim_reference.strip() if payload.victim_reference else None,
        incident_date=payload.incident_date,
        incident_description=(
            payload.incident_description.strip() if payload.incident_description else None
        ),
        reported_loss_amount=payload.reported_loss_amount,
        reported_loss_currency=payload.reported_loss_currency,
        reporting_channel=payload.reporting_channel.strip() if payload.reporting_channel else None,
        version=1,
    )
    session.add(investigation)
    await session.flush()

    await _record_event(
        session,
        investigation_id=investigation.id,
        actor_id=actor.id,
        event_type=InvestigationEventType.CREATED,
        metadata={
            "reference_id": investigation.reference_id,
            "initial_status": initial_status.value,
            "severity": investigation.severity,
            "priority": investigation.priority,
        },
    )
    return investigation


async def list_investigations(
    session: AsyncSession,
    actor: User,
    *,
    page: int = 1,
    page_size: int = 20,
    search: str | None = None,
    status_filter: InvestigationStatus | None = None,
    severity_filter: InvestigationSeverity | None = None,
    priority_filter: InvestigationPriority | None = None,
    assigned_to_id: str | None = None,
    sort_by: str = "created_at",
    sort_dir: str = "desc",
) -> InvestigationListResponse:
    """List investigations visible to the actor with deterministic pagination."""
    if sort_by not in _SORT_COLUMNS:
        sort_by = "created_at"
    order_col = _SORT_COLUMNS[sort_by]
    order_expr = asc(order_col) if sort_dir.lower() == "asc" else desc(order_col)

    filters: list[Any] = []
    if not has_permission(actor.role, Permission.INVESTIGATIONS_READ_ALL):
        filters.append(
            or_(
                Investigation.created_by_id == actor.id,
                Investigation.assigned_to_id == actor.id,
            )
        )
    if status_filter is not None:
        filters.append(Investigation.status == status_filter.value)
    if severity_filter is not None:
        filters.append(Investigation.severity == severity_filter.value)
    if priority_filter is not None:
        filters.append(Investigation.priority == priority_filter.value)
    if assigned_to_id is not None:
        filters.append(Investigation.assigned_to_id == assigned_to_id)
    if search and search.strip():
        pattern = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(Investigation.reference_id).like(pattern),
                func.lower(Investigation.title).like(pattern),
            )
        )

    count_stmt = select(func.count(Investigation.id)).where(*filters)
    total = int((await session.execute(count_stmt)).scalar_one())

    offset = (page - 1) * page_size
    stmt = (
        select(Investigation)
        .where(*filters)
        .order_by(order_expr, Investigation.id.asc())
        .offset(offset)
        .limit(page_size)
    )
    rows = (await session.execute(stmt)).scalars().all()

    user_ids: set[str] = set()
    for row in rows:
        user_ids.add(row.created_by_id)
        if row.assigned_to_id:
            user_ids.add(row.assigned_to_id)
    users_map = await _load_users_map(session, user_ids)

    items = [
        InvestigationListItem(
            id=row.id,
            reference_id=row.reference_id,
            title=row.title,
            category=row.category,
            severity=InvestigationSeverity(row.severity),
            priority=InvestigationPriority(row.priority),
            status=InvestigationStatus(row.status),
            created_by=users_map[row.created_by_id],
            assigned_to=users_map.get(row.assigned_to_id) if row.assigned_to_id else None,
            reported_loss_amount=_format_decimal(row.reported_loss_amount),
            reported_loss_currency=row.reported_loss_currency,
            version=row.version,
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]
    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return InvestigationListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def update_investigation(
    session: AsyncSession,
    investigation_id: str,
    actor: User,
    payload: UpdateInvestigationRequest,
) -> Investigation:
    """Update editable investigation metadata with closed-case and version guards."""
    investigation = await get_investigation_or_raise(session, investigation_id, actor)
    if not can_modify_investigation(actor, investigation):
        raise InvestigationForbiddenError("Insufficient permissions to update this investigation.")
    if investigation.status == InvestigationStatus.CLOSED.value:
        raise InvestigationConflictError("Closed investigations cannot be edited directly.")
    if payload.version is not None and payload.version != investigation.version:
        raise InvestigationConflictError(
            "Investigation was modified by another request. Refresh and try again."
        )
    expected_version = payload.version if payload.version is not None else investigation.version

    changes: dict[str, dict[str, Any]] = {}
    updates = payload.model_dump(exclude_unset=True, exclude={"version"})
    for field_name, new_value in updates.items():
        if isinstance(new_value, str):
            new_value = new_value.strip() or None
        if isinstance(new_value, (InvestigationSeverity, InvestigationPriority)):
            new_value = new_value.value
        old_value = getattr(investigation, field_name)
        if old_value != new_value:
            setattr(investigation, field_name, new_value)
            # Avoid logging free-text incident descriptions verbatim in audit metadata.
            if field_name in {"description", "incident_description"}:
                changes[field_name] = {"changed": True}
            else:
                changes[field_name] = {
                    "from": str(old_value) if old_value is not None else None,
                    "to": str(new_value) if new_value is not None else None,
                }

    if investigation.reported_loss_amount is not None and not investigation.reported_loss_currency:
        raise InvestigationError("reported_loss_currency is required when an amount is provided.")

    if changes:
        field_values = {k: getattr(investigation, k) for k in changes}
        # Revert in-memory pending mutation so only the CAS UPDATE writes to the DB.
        await session.refresh(investigation)
        await _atomic_versioned_update(
            session,
            investigation_id=investigation.id,
            expected_version=expected_version,
            values=field_values,
        )
        await _record_event(
            session,
            investigation_id=investigation.id,
            actor_id=actor.id,
            event_type=InvestigationEventType.UPDATED,
            metadata={"changes": changes},
        )
        return await _reload_investigation(session, investigation.id)
    return investigation


async def assign_investigation(
    session: AsyncSession,
    investigation_id: str,
    actor: User,
    assigned_to_id: str | None,
    *,
    expected_version: int | None = None,
) -> Investigation:
    """Assign or unassign an investigation (ADMIN / investigations:assign)."""
    investigation = await get_investigation_or_raise(session, investigation_id, actor)
    if not has_permission(actor.role, Permission.INVESTIGATIONS_ASSIGN):
        raise InvestigationForbiddenError("Insufficient permissions to assign investigations.")
    if expected_version is not None and expected_version != investigation.version:
        raise InvestigationConflictError(
            "Investigation was modified by another request. Refresh and try again."
        )

    if assigned_to_id is not None:
        target_res = await session.execute(select(User).where(User.id == assigned_to_id))
        target = target_res.scalar_one_or_none()
        if target is None or target.status != AccountStatus.ACTIVE.value:
            raise InvalidAssigneeError("Target assignee does not exist or is not ACTIVE.")

    previous_id = investigation.assigned_to_id
    if previous_id == assigned_to_id:
        return investigation

    await _atomic_versioned_update(
        session,
        investigation_id=investigation.id,
        expected_version=investigation.version,
        values={"assigned_to_id": assigned_to_id},
    )
    await _record_event(
        session,
        investigation_id=investigation.id,
        actor_id=actor.id,
        event_type=InvestigationEventType.ASSIGNED,
        metadata={"from_user_id": previous_id, "to_user_id": assigned_to_id},
    )
    return await _reload_investigation(session, investigation.id)


async def change_investigation_status(
    session: AsyncSession,
    investigation_id: str,
    actor: User,
    target_status: InvestigationStatus,
    *,
    expected_version: int | None = None,
) -> Investigation:
    """Validate and apply an explicit lifecycle transition."""
    investigation = await get_investigation_or_raise(session, investigation_id, actor)
    if not can_modify_investigation(actor, investigation):
        raise InvestigationForbiddenError("Insufficient permissions to change status.")
    if expected_version is not None and expected_version != investigation.version:
        raise InvestigationConflictError(
            "Investigation was modified by another request. Refresh and try again."
        )
    if target_status == InvestigationStatus.CLOSED:
        raise InvestigationConflictError("Use the /close endpoint with a closure reason.")
    if not can_transition(investigation.status, target_status):
        raise InvestigationConflictError(
            f"Invalid transition from {investigation.status} to {target_status.value}."
        )

    previous_status = investigation.status
    values: dict[str, Any] = {"status": target_status.value}
    if target_status == InvestigationStatus.OPEN and investigation.opened_at is None:
        values["opened_at"] = datetime.now(tz=UTC)
    await _atomic_versioned_update(
        session,
        investigation_id=investigation.id,
        expected_version=investigation.version,
        values=values,
    )
    await _record_event(
        session,
        investigation_id=investigation.id,
        actor_id=actor.id,
        event_type=InvestigationEventType.STATUS_CHANGED,
        metadata={"from_status": previous_status, "to_status": target_status.value},
    )
    return await _reload_investigation(session, investigation.id)


async def close_investigation(
    session: AsyncSession,
    investigation_id: str,
    actor: User,
    closure_reason: str,
    *,
    expected_version: int | None = None,
) -> Investigation:
    """Close an investigation with a mandatory closure reason and timestamp."""
    investigation = await get_investigation_or_raise(session, investigation_id, actor)
    if not has_permission(
        actor.role, Permission.INVESTIGATIONS_CLOSE
    ) or not can_view_investigation(actor, investigation):
        raise InvestigationForbiddenError("Insufficient permissions to close this investigation.")
    if expected_version is not None and expected_version != investigation.version:
        raise InvestigationConflictError(
            "Investigation was modified by another request. Refresh and try again."
        )
    cleaned_reason = closure_reason.strip()
    if len(cleaned_reason) < 5:
        raise InvestigationError(
            "Closure reason must contain at least 5 non-whitespace characters."
        )
    if not can_transition(investigation.status, InvestigationStatus.CLOSED):
        raise InvestigationConflictError(
            f"Cannot close investigation from status {investigation.status}."
        )

    previous_status = investigation.status
    now = datetime.now(tz=UTC)
    await _atomic_versioned_update(
        session,
        investigation_id=investigation.id,
        expected_version=investigation.version,
        values={
            "status": InvestigationStatus.CLOSED.value,
            "closed_at": now,
            "closure_reason": cleaned_reason,
        },
    )
    await _record_event(
        session,
        investigation_id=investigation.id,
        actor_id=actor.id,
        event_type=InvestigationEventType.CLOSED,
        metadata={
            "from_status": previous_status,
            "to_status": InvestigationStatus.CLOSED.value,
            "closure_reason": cleaned_reason,
        },
    )
    return await _reload_investigation(session, investigation.id)


async def reopen_investigation(
    session: AsyncSession,
    investigation_id: str,
    actor: User,
    *,
    expected_version: int | None = None,
) -> Investigation:
    """Reopen a closed investigation (ADMIN / investigations:reopen only)."""
    investigation = await get_investigation_or_raise(session, investigation_id, actor)
    if not has_permission(actor.role, Permission.INVESTIGATIONS_REOPEN):
        raise InvestigationForbiddenError("Only administrators can reopen closed investigations.")
    if expected_version is not None and expected_version != investigation.version:
        raise InvestigationConflictError(
            "Investigation was modified by another request. Refresh and try again."
        )
    if investigation.status != InvestigationStatus.CLOSED.value:
        raise InvestigationConflictError("Only CLOSED investigations can be reopened.")

    await _atomic_versioned_update(
        session,
        investigation_id=investigation.id,
        expected_version=investigation.version,
        values={
            "status": InvestigationStatus.UNDER_INVESTIGATION.value,
            "closed_at": None,
            "closure_reason": None,
        },
    )
    await _record_event(
        session,
        investigation_id=investigation.id,
        actor_id=actor.id,
        event_type=InvestigationEventType.REOPENED,
        metadata={
            "from_status": InvestigationStatus.CLOSED.value,
            "to_status": InvestigationStatus.UNDER_INVESTIGATION.value,
        },
    )
    return await _reload_investigation(session, investigation.id)


def _compute_audit_statuses(events: list[InvestigationAuditEvent]) -> dict[str, str]:
    """Compute honest per-event internal chain verification status.

    Returns CHAINED_VERIFIED only when sequence, prev_hash link, and SHA-256
    digest actually verify against the internal chain (NOT external checkpoints).
    """
    statuses: dict[str, str] = {}
    chained_rows: list[InvestigationAuditEvent] = []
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
            chained_items.append(_row_to_chained_event(e))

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


async def list_audit_events(
    session: AsyncSession,
    investigation_id: str,
    actor: User,
) -> list[InvestigationAuditEventResponse]:
    """Return append-only audit history with live internal chain verification."""
    await get_investigation_or_raise(session, investigation_id, actor)
    result = await session.execute(
        select(InvestigationAuditEvent)
        .where(InvestigationAuditEvent.investigation_id == investigation_id)
        .order_by(InvestigationAuditEvent.created_at.desc(), InvestigationAuditEvent.id.desc())
    )
    events = list(result.scalars().all())
    status_map = _compute_audit_statuses(events)
    actor_ids = {e.actor_id for e in events if e.actor_id}
    users_map = await _load_users_map(session, actor_ids)
    return [
        InvestigationAuditEventResponse(
            id=e.id,
            investigation_id=e.investigation_id,
            actor=users_map.get(e.actor_id) if e.actor_id else None,
            event_type=e.event_type,
            metadata_json=e.metadata_json,
            created_at=e.created_at,
            chain_seq=e.chain_seq,
            event_hash=e.event_hash,
            chain_status=status_map[e.id],  # type: ignore[arg-type]
        )
        for e in events
    ]


async def list_assignable_users(session: AsyncSession) -> list[UserSummary]:
    """Return ACTIVE accounts eligible for investigation assignment."""
    result = await session.execute(
        select(User)
        .where(User.status == AccountStatus.ACTIVE.value)
        .order_by(User.display_name.asc(), User.email.asc())
    )
    return [UserSummary.model_validate(u) for u in result.scalars().all()]
