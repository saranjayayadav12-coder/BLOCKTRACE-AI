"""Business logic and data access for Victim Intelligence Intake.

Security & privacy invariants:
- Authorization inherits investigation visibility (`can_view_investigation`,
  `can_modify_investigation`) so IDOR is prevented consistently.
- Victim contact PII is omitted from list responses, audit logs, and redacted
  for read-only roles (ANALYST / VIEWER).
- Evidence uploads validate extension, MIME, size, and magic bytes, compute
  SHA-256 at ingestion, store privately via S3StorageClient, and return an
  honest unavailable error when object storage is disabled/unreachable.
"""

import hashlib
import logging
import math
import secrets
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any
from uuid import uuid4

from apps.api.app.core.config import get_settings
from apps.api.app.core.provenance import ChainNetwork, ProvenanceStatus
from apps.api.app.modules.auth.models import User
from apps.api.app.modules.auth.permissions import Permission, has_permission
from apps.api.app.modules.intake.audit_verify import compute_intake_audit_statuses
from apps.api.app.modules.intake.lifecycle import (
    IdentifierVerificationStatus,
    IndicatorType,
    IntakeEventType,
    IntakeStatus,
    LossConfidence,
    WalletRole,
    can_transition_intake,
)
from apps.api.app.modules.intake.models import (
    IntakeEvidenceAttachment,
    IntakeProcessingEvent,
    VictimIntakeSubmission,
    VictimReportedIndicator,
    VictimReportedTransaction,
    VictimReportedWallet,
)
from apps.api.app.modules.intake.schemas import (
    AddIndicatorRequest,
    AddTransactionRequest,
    AddWalletRequest,
    CreateIntakeRequest,
    EvidenceAttachmentResponse,
    IndicatorResponse,
    IntakeDetailResponse,
    IntakeListItem,
    IntakeListResponse,
    IntakeProcessingEventResponse,
    TransactionResponse,
    UpdateIntakeDraftRequest,
    WalletResponse,
)
from apps.api.app.modules.intake.validation import (
    validate_evidence_file,
    validate_transaction_hash,
    validate_wallet_address,
)
from apps.api.app.modules.investigations.models import Investigation
from apps.api.app.modules.investigations.service import (
    InvestigationForbiddenError,
    InvestigationNotFoundError,
    can_modify_investigation,
    can_view_investigation,
    get_investigation_or_raise,
)
from services.evidence.audit_chain import GENESIS_HASH, compute_event_hash
from services.evidence.storage import S3StorageClient, StorageConfig, StorageError
from sqlalchemy import func, or_, select, text, update
from sqlalchemy.ext.asyncio import AsyncSession

logger = logging.getLogger(__name__)


class IntakeError(Exception):
    """Base domain exception for victim intake operations."""


class IntakeNotFoundError(IntakeError):
    """Raised when an intake submission or attachment does not exist."""


class IntakeForbiddenError(IntakeError):
    """Raised when actor lacks access or permission for an intake action."""


class IntakeConflictError(IntakeError):
    """Raised on invalid state transitions, editing non-drafts, or stale versions."""


class IntakeStorageUnavailableError(IntakeError):
    """Raised when S3-compatible object storage is disabled or unreachable."""


def _generate_intake_ref() -> str:
    year = datetime.now(tz=UTC).year
    return f"INT-{year}-{secrets.token_hex(3).upper()}"


def _format_decimal(value: Decimal | None) -> str | None:
    if value is None:
        return None
    return format(value, "f")


def _can_view_pii(user: User) -> bool:
    """Restrict victim contact PII to roles permitted to manage investigations."""
    return has_permission(user.role, Permission.INVESTIGATIONS_WRITE)


def _build_storage_client() -> S3StorageClient:
    settings = get_settings()
    if not settings.s3_enabled:
        raise IntakeStorageUnavailableError(
            "Object storage is disabled (S3_ENABLED=false). Evidence upload is unavailable."
        )
    if not settings.s3_configured:
        raise IntakeStorageUnavailableError(
            "Object storage is enabled but incomplete. Evidence upload is unavailable."
        )
    assert settings.s3_endpoint is not None
    assert settings.s3_access_key is not None
    assert settings.s3_secret_key is not None
    return S3StorageClient(
        StorageConfig(
            endpoint=settings.s3_endpoint,
            access_key=settings.s3_access_key.get_secret_value(),
            secret_key=settings.s3_secret_key.get_secret_value(),
            bucket=settings.s3_bucket,
            region=settings.s3_region,
            secure=settings.s3_secure,
        )
    )


async def _record_event(
    session: AsyncSession,
    *,
    intake_id: str,
    actor_id: str,
    event_type: IntakeEventType,
    metadata: dict[str, Any],
) -> IntakeProcessingEvent:
    """Append a cryptographically hash-chained intake event inside caller's transaction."""
    bind = session.get_bind()
    lock_key = f"intake:{intake_id}"
    if bind is not None and bind.dialect.name == "postgresql":
        await session.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
            {"lock_key": lock_key},
        )

    last_res = await session.execute(
        select(IntakeProcessingEvent.chain_seq, IntakeProcessingEvent.event_hash)
        .where(
            IntakeProcessingEvent.intake_id == intake_id,
            IntakeProcessingEvent.chain_seq.is_not(None),
        )
        .order_by(IntakeProcessingEvent.chain_seq.desc())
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
        "investigation_id": lock_key,
        "event_type": event_type.value,
        "actor_id": actor_id,
        "metadata": dict(metadata),
        "created_at": created_at.isoformat(),
    }
    event_hash = compute_event_hash(prev_hash, core_payload)

    event = IntakeProcessingEvent(
        id=event_id,
        intake_id=intake_id,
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


async def _atomic_versioned_update(
    session: AsyncSession,
    *,
    intake_id: str,
    expected_version: int,
    values: dict[str, Any],
) -> None:
    now = datetime.now(tz=UTC)
    stmt = (
        update(VictimIntakeSubmission)
        .where(
            VictimIntakeSubmission.id == intake_id,
            VictimIntakeSubmission.version == expected_version,
        )
        .values(**values, version=expected_version + 1, updated_at=now)
    )
    result = await session.execute(stmt)
    if (result.rowcount or 0) != 1:  # type: ignore[attr-defined]
        raise IntakeConflictError(
            "Intake submission was modified by another request. Refresh and try again."
        )
    await session.flush()


async def _reload_intake(session: AsyncSession, intake_id: str) -> VictimIntakeSubmission:
    result = await session.execute(
        select(VictimIntakeSubmission)
        .where(VictimIntakeSubmission.id == intake_id)
        .execution_options(populate_existing=True)
    )
    return result.scalar_one()


async def _get_authorized_intake(
    session: AsyncSession,
    intake_id: str,
    actor: User,
    *,
    require_write: bool = False,
) -> tuple[VictimIntakeSubmission, Investigation]:
    result = await session.execute(
        select(VictimIntakeSubmission).where(VictimIntakeSubmission.id == intake_id)
    )
    intake = result.scalar_one_or_none()
    if intake is None:
        raise IntakeNotFoundError("Intake submission not found.")

    inv_res = await session.execute(
        select(Investigation).where(Investigation.id == intake.investigation_id)
    )
    investigation = inv_res.scalar_one_or_none()
    if investigation is None:
        raise IntakeNotFoundError("Linked investigation not found.")

    if not can_view_investigation(actor, investigation):
        raise IntakeForbiddenError("You do not have access to this intake submission.")
    if require_write and not can_modify_investigation(actor, investigation):
        raise IntakeForbiddenError("Insufficient permissions to modify this intake submission.")
    return intake, investigation


async def serialize_intake(
    session: AsyncSession,
    intake: VictimIntakeSubmission,
    actor: User,
) -> IntakeDetailResponse:
    """Serialize full intake detail with role-appropriate PII redaction."""
    wallets = (
        (
            await session.execute(
                select(VictimReportedWallet)
                .where(VictimReportedWallet.intake_id == intake.id)
                .order_by(VictimReportedWallet.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    txs = (
        (
            await session.execute(
                select(VictimReportedTransaction)
                .where(VictimReportedTransaction.intake_id == intake.id)
                .order_by(VictimReportedTransaction.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    indicators = (
        (
            await session.execute(
                select(VictimReportedIndicator)
                .where(VictimReportedIndicator.intake_id == intake.id)
                .order_by(VictimReportedIndicator.created_at.asc())
            )
        )
        .scalars()
        .all()
    )
    attachments = (
        (
            await session.execute(
                select(IntakeEvidenceAttachment)
                .where(IntakeEvidenceAttachment.intake_id == intake.id)
                .order_by(IntakeEvidenceAttachment.uploaded_at.asc())
            )
        )
        .scalars()
        .all()
    )

    show_pii = _can_view_pii(actor)
    return IntakeDetailResponse(
        id=intake.id,
        reference_id=intake.reference_id,
        investigation_id=intake.investigation_id,
        created_by_id=intake.created_by_id,
        status=IntakeStatus(intake.status),
        provenance_status=ProvenanceStatus(intake.provenance_status),
        rejection_reason=intake.rejection_reason,
        reporter_name=intake.reporter_name if show_pii else None,
        contact_email=intake.contact_email if show_pii else None,
        contact_phone=intake.contact_phone if show_pii else None,
        preferred_contact_method=intake.preferred_contact_method if show_pii else None,
        country=intake.country,
        jurisdiction=intake.jurisdiction,
        incident_description=intake.incident_description,
        incident_date=intake.incident_date,
        communication_channel=intake.communication_channel,
        fraud_category=intake.fraud_category,
        reported_loss_amount=_format_decimal(intake.reported_loss_amount),
        reported_loss_currency=intake.reported_loss_currency,
        loss_confidence=LossConfidence(intake.loss_confidence),
        investigative_notes=intake.investigative_notes,
        version=intake.version,
        submitted_at=intake.submitted_at,
        processed_at=intake.processed_at,
        created_at=intake.created_at,
        updated_at=intake.updated_at,
        wallets=[
            WalletResponse(
                id=w.id,
                intake_id=w.intake_id,
                network=ChainNetwork(w.network),
                reported_address=w.reported_address,
                normalized_address=w.normalized_address,
                wallet_role=WalletRole(w.wallet_role),
                reported_exchange_name=w.reported_exchange_name,
                label_notes=w.label_notes,
                verification_status=IdentifierVerificationStatus(w.verification_status),
                created_at=w.created_at,
            )
            for w in wallets
        ],
        transactions=[
            TransactionResponse(
                id=t.id,
                intake_id=t.intake_id,
                network=ChainNetwork(t.network),
                reported_tx_hash=t.reported_tx_hash,
                normalized_tx_hash=t.normalized_tx_hash,
                token_identifier=t.token_identifier,
                reported_asset_symbol=t.reported_asset_symbol,
                reported_amount=_format_decimal(t.reported_amount),
                reported_currency=t.reported_currency,
                tx_timestamp=t.tx_timestamp,
                verification_status=IdentifierVerificationStatus(t.verification_status),
                created_at=t.created_at,
            )
            for t in txs
        ],
        indicators=[
            IndicatorResponse(
                id=i.id,
                intake_id=i.intake_id,
                indicator_type=IndicatorType(i.indicator_type),
                reported_value=i.reported_value,
                notes=i.notes,
                verification_status=IdentifierVerificationStatus(i.verification_status),
                created_at=i.created_at,
            )
            for i in indicators
        ],
        evidence_attachments=[
            EvidenceAttachmentResponse(
                id=a.id,
                intake_id=a.intake_id,
                original_filename=a.original_filename,
                content_type=a.content_type,
                size_bytes=a.size_bytes,
                sha256_digest=a.sha256_digest,
                uploaded_by_id=a.uploaded_by_id,
                uploaded_at=a.uploaded_at,
            )
            for a in attachments
        ],
    )


async def create_intake_draft(
    session: AsyncSession,
    actor: User,
    payload: CreateIntakeRequest,
) -> VictimIntakeSubmission:
    try:
        investigation = await get_investigation_or_raise(session, payload.investigation_id, actor)
    except InvestigationNotFoundError as exc:
        raise IntakeNotFoundError(str(exc)) from exc
    except InvestigationForbiddenError as exc:
        raise IntakeForbiddenError(str(exc)) from exc

    if not can_modify_investigation(actor, investigation):
        raise IntakeForbiddenError("Insufficient permissions to create intake for this case.")
    if payload.reported_loss_amount is not None and not payload.reported_loss_currency:
        raise IntakeError("reported_loss_currency is required when an amount is provided.")

    intake = VictimIntakeSubmission(
        reference_id=_generate_intake_ref(),
        investigation_id=investigation.id,
        created_by_id=actor.id,
        status=IntakeStatus.DRAFT.value,
        provenance_status=ProvenanceStatus.UNAVAILABLE.value,
        reporter_name=payload.reporter_name.strip() if payload.reporter_name else None,
        contact_email=payload.contact_email.strip().lower() if payload.contact_email else None,
        contact_phone=payload.contact_phone.strip() if payload.contact_phone else None,
        preferred_contact_method=(
            payload.preferred_contact_method.strip() if payload.preferred_contact_method else None
        ),
        country=payload.country.strip() if payload.country else None,
        jurisdiction=payload.jurisdiction.strip() if payload.jurisdiction else None,
        incident_description=payload.incident_description.strip(),
        incident_date=payload.incident_date,
        communication_channel=(
            payload.communication_channel.strip() if payload.communication_channel else None
        ),
        fraud_category=payload.fraud_category.strip() if payload.fraud_category else None,
        reported_loss_amount=payload.reported_loss_amount,
        reported_loss_currency=payload.reported_loss_currency,
        loss_confidence=payload.loss_confidence.value,
        investigative_notes=(
            payload.investigative_notes.strip() if payload.investigative_notes else None
        ),
        version=1,
    )
    session.add(intake)
    await session.flush()

    await _record_event(
        session,
        intake_id=intake.id,
        actor_id=actor.id,
        event_type=IntakeEventType.DRAFT_CREATED,
        metadata={
            "reference_id": intake.reference_id,
            "investigation_id": investigation.id,
        },
    )
    return intake


async def list_intakes(
    session: AsyncSession,
    actor: User,
    *,
    page: int = 1,
    page_size: int = 20,
    investigation_id: str | None = None,
    status_filter: IntakeStatus | None = None,
    jurisdiction: str | None = None,
    search: str | None = None,
) -> IntakeListResponse:
    filters: list[Any] = []
    if not has_permission(actor.role, Permission.INVESTIGATIONS_READ_ALL):
        filters.append(
            or_(
                Investigation.created_by_id == actor.id,
                Investigation.assigned_to_id == actor.id,
            )
        )
    if investigation_id:
        filters.append(VictimIntakeSubmission.investigation_id == investigation_id)
    if status_filter is not None:
        filters.append(VictimIntakeSubmission.status == status_filter.value)
    if jurisdiction and jurisdiction.strip():
        filters.append(
            func.lower(VictimIntakeSubmission.jurisdiction) == jurisdiction.strip().lower()
        )
    if search and search.strip():
        pattern = f"%{search.strip().lower()}%"
        filters.append(
            or_(
                func.lower(VictimIntakeSubmission.reference_id).like(pattern),
                func.lower(VictimIntakeSubmission.fraud_category).like(pattern),
            )
        )

    base_join = select(VictimIntakeSubmission).join(
        Investigation, VictimIntakeSubmission.investigation_id == Investigation.id
    )
    total = int(
        (
            await session.execute(
                select(func.count(VictimIntakeSubmission.id))
                .select_from(VictimIntakeSubmission)
                .join(Investigation, VictimIntakeSubmission.investigation_id == Investigation.id)
                .where(*filters)
            )
        ).scalar_one()
    )

    rows = (
        (
            await session.execute(
                base_join.where(*filters)
                .order_by(VictimIntakeSubmission.created_at.desc(), VictimIntakeSubmission.id.asc())
                .offset((page - 1) * page_size)
                .limit(page_size)
            )
        )
        .scalars()
        .all()
    )

    items: list[IntakeListItem] = []
    for row in rows:
        w_count = int(
            (
                await session.execute(
                    select(func.count(VictimReportedWallet.id)).where(
                        VictimReportedWallet.intake_id == row.id
                    )
                )
            ).scalar_one()
        )
        t_count = int(
            (
                await session.execute(
                    select(func.count(VictimReportedTransaction.id)).where(
                        VictimReportedTransaction.intake_id == row.id
                    )
                )
            ).scalar_one()
        )
        e_count = int(
            (
                await session.execute(
                    select(func.count(IntakeEvidenceAttachment.id)).where(
                        IntakeEvidenceAttachment.intake_id == row.id
                    )
                )
            ).scalar_one()
        )
        items.append(
            IntakeListItem(
                id=row.id,
                reference_id=row.reference_id,
                investigation_id=row.investigation_id,
                status=IntakeStatus(row.status),
                provenance_status=ProvenanceStatus(row.provenance_status),
                country=row.country,
                jurisdiction=row.jurisdiction,
                fraud_category=row.fraud_category,
                reported_loss_amount=_format_decimal(row.reported_loss_amount),
                reported_loss_currency=row.reported_loss_currency,
                loss_confidence=LossConfidence(row.loss_confidence),
                wallet_count=w_count,
                transaction_count=t_count,
                evidence_count=e_count,
                version=row.version,
                submitted_at=row.submitted_at,
                created_at=row.created_at,
                updated_at=row.updated_at,
            )
        )

    total_pages = math.ceil(total / page_size) if total > 0 else 0
    return IntakeListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=total_pages,
    )


async def get_intake_detail(
    session: AsyncSession,
    intake_id: str,
    actor: User,
) -> IntakeDetailResponse:
    intake, _ = await _get_authorized_intake(session, intake_id, actor)
    return await serialize_intake(session, intake, actor)


async def update_intake_draft(
    session: AsyncSession,
    intake_id: str,
    actor: User,
    payload: UpdateIntakeDraftRequest,
) -> VictimIntakeSubmission:
    intake, _ = await _get_authorized_intake(session, intake_id, actor, require_write=True)
    if intake.status != IntakeStatus.DRAFT.value:
        raise IntakeConflictError("Only DRAFT intake submissions may be edited.")
    if payload.version is not None and payload.version != intake.version:
        raise IntakeConflictError(
            "Intake submission was modified by another request. Refresh and try again."
        )

    expected_version = payload.version if payload.version is not None else intake.version
    updates = payload.model_dump(exclude_unset=True, exclude={"version"})
    values: dict[str, Any] = {}
    changed_fields: list[str] = []

    for field_name, new_value in updates.items():
        if isinstance(new_value, LossConfidence):
            new_value = new_value.value
        elif isinstance(new_value, str):
            cleaned = new_value.strip()
            new_value = cleaned.lower() if field_name == "contact_email" else (cleaned or None)
        if getattr(intake, field_name) != new_value:
            values[field_name] = new_value
            changed_fields.append(field_name)

    if values:
        await _atomic_versioned_update(
            session,
            intake_id=intake.id,
            expected_version=expected_version,
            values=values,
        )
        # Never store PII values in audit metadata — field names only.
        await _record_event(
            session,
            intake_id=intake.id,
            actor_id=actor.id,
            event_type=IntakeEventType.DRAFT_UPDATED,
            metadata={"changed_fields": changed_fields},
        )
        return await _reload_intake(session, intake.id)
    return intake


async def transition_intake(
    session: AsyncSession,
    intake_id: str,
    actor: User,
    target: IntakeStatus,
    event_type: IntakeEventType,
    *,
    expected_version: int | None = None,
    rejection_reason: str | None = None,
) -> VictimIntakeSubmission:
    intake, _ = await _get_authorized_intake(session, intake_id, actor, require_write=True)
    if expected_version is not None and expected_version != intake.version:
        raise IntakeConflictError(
            "Intake submission was modified by another request. Refresh and try again."
        )
    if not can_transition_intake(intake.status, target):
        raise IntakeConflictError(
            f"Invalid intake transition from {intake.status} to {target.value}."
        )

    now = datetime.now(tz=UTC)
    values: dict[str, Any] = {"status": target.value}
    if target == IntakeStatus.SUBMITTED:
        values["submitted_at"] = now
    if target in {
        IntakeStatus.ACCEPTED,
        IntakeStatus.REJECTED,
        IntakeStatus.LINKED_TO_INVESTIGATION,
    }:
        values["processed_at"] = now
    if target == IntakeStatus.REJECTED:
        values["rejection_reason"] = rejection_reason

    previous_status = intake.status
    await _atomic_versioned_update(
        session,
        intake_id=intake.id,
        expected_version=intake.version,
        values=values,
    )
    meta: dict[str, Any] = {"from_status": previous_status, "to_status": target.value}
    if rejection_reason:
        meta["rejection_reason"] = rejection_reason
    await _record_event(
        session,
        intake_id=intake.id,
        actor_id=actor.id,
        event_type=event_type,
        metadata=meta,
    )
    return await _reload_intake(session, intake.id)


async def add_wallet(
    session: AsyncSession,
    intake_id: str,
    actor: User,
    payload: AddWalletRequest,
) -> VictimReportedWallet:
    intake, _ = await _get_authorized_intake(session, intake_id, actor, require_write=True)
    if intake.status in {IntakeStatus.REJECTED.value, IntakeStatus.LINKED_TO_INVESTIGATION.value}:
        raise IntakeConflictError("Cannot add wallets to a finalized intake submission.")

    normalized, v_status = validate_wallet_address(payload.network, payload.reported_address)
    if normalized is not None:
        dup_wallet = await session.execute(
            select(VictimReportedWallet.id).where(
                VictimReportedWallet.intake_id == intake.id,
                VictimReportedWallet.network == payload.network.value,
                VictimReportedWallet.normalized_address == normalized,
            )
        )
        if dup_wallet.scalar_one_or_none() is not None:
            raise IntakeConflictError(
                "This wallet address has already been recorded on this intake submission."
            )
    wallet = VictimReportedWallet(
        intake_id=intake.id,
        network=payload.network.value,
        reported_address=payload.reported_address,
        normalized_address=normalized,
        wallet_role=payload.wallet_role.value,
        reported_exchange_name=(
            payload.reported_exchange_name.strip() if payload.reported_exchange_name else None
        ),
        label_notes=payload.label_notes.strip() if payload.label_notes else None,
        verification_status=v_status.value,
    )
    session.add(wallet)
    await session.flush()

    await _record_event(
        session,
        intake_id=intake.id,
        actor_id=actor.id,
        event_type=IntakeEventType.WALLET_ADDED,
        metadata={
            "wallet_id": wallet.id,
            "network": wallet.network,
            "verification_status": wallet.verification_status,
        },
    )
    return wallet


async def add_transaction(
    session: AsyncSession,
    intake_id: str,
    actor: User,
    payload: AddTransactionRequest,
) -> VictimReportedTransaction:
    intake, _ = await _get_authorized_intake(session, intake_id, actor, require_write=True)
    if intake.status in {IntakeStatus.REJECTED.value, IntakeStatus.LINKED_TO_INVESTIGATION.value}:
        raise IntakeConflictError("Cannot add transactions to a finalized intake submission.")

    normalized, v_status = validate_transaction_hash(payload.network, payload.reported_tx_hash)
    if normalized is not None:
        dup_tx = await session.execute(
            select(VictimReportedTransaction.id).where(
                VictimReportedTransaction.intake_id == intake.id,
                VictimReportedTransaction.network == payload.network.value,
                VictimReportedTransaction.normalized_tx_hash == normalized,
            )
        )
        if dup_tx.scalar_one_or_none() is not None:
            raise IntakeConflictError(
                "This transaction hash has already been recorded on this intake submission."
            )
    tx = VictimReportedTransaction(
        intake_id=intake.id,
        network=payload.network.value,
        reported_tx_hash=payload.reported_tx_hash,
        normalized_tx_hash=normalized,
        token_identifier=payload.token_identifier.strip() if payload.token_identifier else None,
        reported_asset_symbol=(
            payload.reported_asset_symbol.strip().upper() if payload.reported_asset_symbol else None
        ),
        reported_amount=payload.reported_amount,
        reported_currency=(
            payload.reported_currency.strip().upper() if payload.reported_currency else None
        ),
        tx_timestamp=payload.tx_timestamp,
        verification_status=v_status.value,
    )
    session.add(tx)
    await session.flush()

    await _record_event(
        session,
        intake_id=intake.id,
        actor_id=actor.id,
        event_type=IntakeEventType.TRANSACTION_ADDED,
        metadata={
            "transaction_id": tx.id,
            "network": tx.network,
            "verification_status": tx.verification_status,
        },
    )
    return tx


async def add_indicator(
    session: AsyncSession,
    intake_id: str,
    actor: User,
    payload: AddIndicatorRequest,
) -> VictimReportedIndicator:
    intake, _ = await _get_authorized_intake(session, intake_id, actor, require_write=True)
    if intake.status in {IntakeStatus.REJECTED.value, IntakeStatus.LINKED_TO_INVESTIGATION.value}:
        raise IntakeConflictError("Cannot add indicators to a finalized intake submission.")

    indicator = VictimReportedIndicator(
        intake_id=intake.id,
        indicator_type=payload.indicator_type.value,
        reported_value=payload.reported_value.strip(),
        notes=payload.notes.strip() if payload.notes else None,
        verification_status=IdentifierVerificationStatus.UNVERIFIED.value,
    )
    session.add(indicator)
    await session.flush()

    await _record_event(
        session,
        intake_id=intake.id,
        actor_id=actor.id,
        event_type=IntakeEventType.INDICATOR_ADDED,
        metadata={
            "indicator_id": indicator.id,
            "indicator_type": indicator.indicator_type,
        },
    )
    return indicator


async def upload_evidence(
    session: AsyncSession,
    intake_id: str,
    actor: User,
    *,
    filename: str,
    content_type: str,
    data: bytes,
    storage_client: S3StorageClient | None = None,
) -> IntakeEvidenceAttachment:
    intake, _ = await _get_authorized_intake(session, intake_id, actor, require_write=True)
    if intake.status in {IntakeStatus.REJECTED.value, IntakeStatus.LINKED_TO_INVESTIGATION.value}:
        raise IntakeConflictError("Cannot upload evidence to a finalized intake submission.")

    try:
        safe_name = validate_evidence_file(filename, content_type, data)
    except ValueError as exc:
        raise IntakeError(str(exc)) from exc

    digest = hashlib.sha256(data).hexdigest()
    dup_ev = await session.execute(
        select(IntakeEvidenceAttachment.id).where(
            IntakeEvidenceAttachment.intake_id == intake.id,
            IntakeEvidenceAttachment.sha256_digest == digest,
        )
    )
    if dup_ev.scalar_one_or_none() is not None:
        raise IntakeConflictError(
            "An identical evidence file (same SHA-256 digest) is already attached to this intake."
        )

    object_key = f"intake/{intake.id}/{uuid4()}-{digest[:12]}"
    client = storage_client or _build_storage_client()

    try:
        client.ensure_bucket()
        client.upload_bytes(object_key, data, content_type=content_type.split(";", 1)[0].strip())
    except StorageError as exc:
        raise IntakeStorageUnavailableError(str(exc)) from exc

    attachment = IntakeEvidenceAttachment(
        intake_id=intake.id,
        object_key=object_key,
        original_filename=safe_name,
        content_type=content_type.split(";", 1)[0].strip().lower(),
        size_bytes=len(data),
        sha256_digest=digest,
        uploaded_by_id=actor.id,
    )
    try:
        session.add(attachment)
        await session.flush()

        await _record_event(
            session,
            intake_id=intake.id,
            actor_id=actor.id,
            event_type=IntakeEventType.EVIDENCE_UPLOADED,
            metadata={
                "attachment_id": attachment.id,
                "size_bytes": attachment.size_bytes,
                "sha256_digest": attachment.sha256_digest,
            },
        )
    except Exception:
        # Best-effort compensating cleanup to avoid orphaned S3 objects.
        try:
            client.delete_object(object_key)
        except StorageError:
            logger.warning("storage_compensating_cleanup=failed object_key=%s", object_key)
        raise
    return attachment


async def download_evidence(
    session: AsyncSession,
    intake_id: str,
    attachment_id: str,
    actor: User,
    storage_client: S3StorageClient | None = None,
) -> tuple[IntakeEvidenceAttachment, bytes]:
    await _get_authorized_intake(session, intake_id, actor)
    result = await session.execute(
        select(IntakeEvidenceAttachment).where(
            IntakeEvidenceAttachment.id == attachment_id,
            IntakeEvidenceAttachment.intake_id == intake_id,
        )
    )
    attachment = result.scalar_one_or_none()
    if attachment is None:
        raise IntakeNotFoundError("Evidence attachment not found.")

    client = storage_client or _build_storage_client()
    try:
        content = client.download_bytes(attachment.object_key)
    except StorageError as exc:
        raise IntakeStorageUnavailableError(str(exc)) from exc

    actual_digest = hashlib.sha256(content).hexdigest()
    if actual_digest != attachment.sha256_digest:
        logger.error(
            "evidence_integrity_mismatch attachment_id=%s expected=%s actual=%s",
            attachment.id,
            attachment.sha256_digest,
            actual_digest,
        )
        raise IntakeStorageUnavailableError(
            "Evidence integrity check failed: stored object SHA-256 does not match recorded digest."
        )
    return attachment, content


async def list_intake_events(
    session: AsyncSession,
    intake_id: str,
    actor: User,
) -> list[IntakeProcessingEventResponse]:
    await _get_authorized_intake(session, intake_id, actor)
    result = await session.execute(
        select(IntakeProcessingEvent)
        .where(IntakeProcessingEvent.intake_id == intake_id)
        .order_by(IntakeProcessingEvent.created_at.desc(), IntakeProcessingEvent.id.desc())
    )
    events = list(result.scalars().all())
    status_map = compute_intake_audit_statuses(events)
    return [
        IntakeProcessingEventResponse(
            id=e.id,
            intake_id=e.intake_id,
            actor_id=e.actor_id,
            event_type=e.event_type,
            metadata_json=e.metadata_json,
            created_at=e.created_at,
            chain_seq=e.chain_seq,
            event_hash=e.event_hash,
            chain_status=status_map[e.id],
        )
        for e in events
    ]
