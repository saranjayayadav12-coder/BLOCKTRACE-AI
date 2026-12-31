"""Versioned REST API routes for Victim Intelligence Intake."""

from apps.api.app.core.provenance import ChainNetwork
from apps.api.app.db.session import get_db_session
from apps.api.app.modules.auth.dependencies import AuthContext, require_permission
from apps.api.app.modules.auth.permissions import Permission
from apps.api.app.modules.intake.lifecycle import (
    IdentifierVerificationStatus,
    IndicatorType,
    IntakeEventType,
    IntakeStatus,
    WalletRole,
)
from apps.api.app.modules.intake.schemas import (
    AddIndicatorRequest,
    AddTransactionRequest,
    AddWalletRequest,
    CreateIntakeRequest,
    EvidenceAttachmentResponse,
    IndicatorResponse,
    IntakeActionVersionRequest,
    IntakeDetailResponse,
    IntakeListResponse,
    IntakeProcessingEventResponse,
    RejectIntakeRequest,
    TransactionResponse,
    UpdateIntakeDraftRequest,
    WalletResponse,
)
from apps.api.app.modules.intake.service import (
    IntakeConflictError,
    IntakeError,
    IntakeForbiddenError,
    IntakeNotFoundError,
    IntakeStorageUnavailableError,
    add_indicator,
    add_transaction,
    add_wallet,
    create_intake_draft,
    download_evidence,
    get_intake_detail,
    list_intake_events,
    list_intakes,
    serialize_intake,
    transition_intake,
    update_intake_draft,
    upload_evidence,
)
from apps.api.app.modules.intake.validation import MAX_EVIDENCE_BYTES_DEFAULT
from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1/intakes", tags=["victim-intake"])

_require_read = require_permission(Permission.INVESTIGATIONS_READ)
_require_write_csrf = require_permission(Permission.INVESTIGATIONS_WRITE, csrf_protected=True)


def _map_error(exc: IntakeError) -> HTTPException:
    if isinstance(exc, IntakeNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, IntakeForbiddenError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, IntakeConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, IntakeStorageUnavailableError):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.post("", response_model=IntakeDetailResponse, status_code=status.HTTP_201_CREATED)
async def create_draft(
    payload: CreateIntakeRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> IntakeDetailResponse:
    try:
        intake = await create_intake_draft(db, auth.user, payload)
        return await serialize_intake(db, intake, auth.user)
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.get("", response_model=IntakeListResponse)
async def list_all(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    investigation_id: str | None = Query(default=None, max_length=36),
    status_filter: IntakeStatus | None = Query(default=None, alias="status"),  # noqa: B008
    jurisdiction: str | None = Query(default=None, max_length=120),
    search: str | None = Query(default=None, max_length=120),
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_read),  # noqa: B008
) -> IntakeListResponse:
    return await list_intakes(
        db,
        auth.user,
        page=page,
        page_size=page_size,
        investigation_id=investigation_id,
        status_filter=status_filter,
        jurisdiction=jurisdiction,
        search=search,
    )


@router.get("/{intake_id}", response_model=IntakeDetailResponse)
async def get_detail(
    intake_id: str,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_read),  # noqa: B008
) -> IntakeDetailResponse:
    try:
        return await get_intake_detail(db, intake_id, auth.user)
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.patch("/{intake_id}", response_model=IntakeDetailResponse)
async def update_draft(
    intake_id: str,
    payload: UpdateIntakeDraftRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> IntakeDetailResponse:
    try:
        intake = await update_intake_draft(db, intake_id, auth.user, payload)
        return await serialize_intake(db, intake, auth.user)
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.post("/{intake_id}/submit", response_model=IntakeDetailResponse)
async def submit(
    intake_id: str,
    payload: IntakeActionVersionRequest | None = None,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> IntakeDetailResponse:
    try:
        intake = await transition_intake(
            db,
            intake_id,
            auth.user,
            IntakeStatus.SUBMITTED,
            IntakeEventType.SUBMITTED,
            expected_version=payload.version if payload else None,
        )
        return await serialize_intake(db, intake, auth.user)
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.post("/{intake_id}/review", response_model=IntakeDetailResponse)
async def start_review(
    intake_id: str,
    payload: IntakeActionVersionRequest | None = None,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> IntakeDetailResponse:
    try:
        intake = await transition_intake(
            db,
            intake_id,
            auth.user,
            IntakeStatus.UNDER_REVIEW,
            IntakeEventType.REVIEW_STARTED,
            expected_version=payload.version if payload else None,
        )
        return await serialize_intake(db, intake, auth.user)
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.post("/{intake_id}/accept", response_model=IntakeDetailResponse)
async def accept(
    intake_id: str,
    payload: IntakeActionVersionRequest | None = None,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> IntakeDetailResponse:
    try:
        intake = await transition_intake(
            db,
            intake_id,
            auth.user,
            IntakeStatus.ACCEPTED,
            IntakeEventType.ACCEPTED,
            expected_version=payload.version if payload else None,
        )
        return await serialize_intake(db, intake, auth.user)
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.post("/{intake_id}/reject", response_model=IntakeDetailResponse)
async def reject(
    intake_id: str,
    payload: RejectIntakeRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> IntakeDetailResponse:
    try:
        intake = await transition_intake(
            db,
            intake_id,
            auth.user,
            IntakeStatus.REJECTED,
            IntakeEventType.REJECTED,
            expected_version=payload.version,
            rejection_reason=payload.rejection_reason,
        )
        return await serialize_intake(db, intake, auth.user)
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.post("/{intake_id}/link", response_model=IntakeDetailResponse)
async def link_to_investigation(
    intake_id: str,
    payload: IntakeActionVersionRequest | None = None,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> IntakeDetailResponse:
    try:
        intake = await transition_intake(
            db,
            intake_id,
            auth.user,
            IntakeStatus.LINKED_TO_INVESTIGATION,
            IntakeEventType.LINKED,
            expected_version=payload.version if payload else None,
        )
        return await serialize_intake(db, intake, auth.user)
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.post("/{intake_id}/wallets", response_model=WalletResponse, status_code=201)
async def create_wallet(
    intake_id: str,
    payload: AddWalletRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> WalletResponse:
    try:
        w = await add_wallet(db, intake_id, auth.user, payload)
        return WalletResponse(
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
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.post("/{intake_id}/transactions", response_model=TransactionResponse, status_code=201)
async def create_transaction(
    intake_id: str,
    payload: AddTransactionRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> TransactionResponse:
    try:
        t = await add_transaction(db, intake_id, auth.user, payload)
        return TransactionResponse(
            id=t.id,
            intake_id=t.intake_id,
            network=ChainNetwork(t.network),
            reported_tx_hash=t.reported_tx_hash,
            normalized_tx_hash=t.normalized_tx_hash,
            token_identifier=t.token_identifier,
            reported_asset_symbol=t.reported_asset_symbol,
            reported_amount=format(t.reported_amount, "f")
            if t.reported_amount is not None
            else None,
            reported_currency=t.reported_currency,
            tx_timestamp=t.tx_timestamp,
            verification_status=IdentifierVerificationStatus(t.verification_status),
            created_at=t.created_at,
        )
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.post("/{intake_id}/indicators", response_model=IndicatorResponse, status_code=201)
async def create_indicator(
    intake_id: str,
    payload: AddIndicatorRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> IndicatorResponse:
    try:
        i = await add_indicator(db, intake_id, auth.user, payload)
        return IndicatorResponse(
            id=i.id,
            intake_id=i.intake_id,
            indicator_type=IndicatorType(i.indicator_type),
            reported_value=i.reported_value,
            notes=i.notes,
            verification_status=IdentifierVerificationStatus(i.verification_status),
            created_at=i.created_at,
        )
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.post("/{intake_id}/evidence", response_model=EvidenceAttachmentResponse, status_code=201)
async def upload_intake_evidence(
    intake_id: str,
    file: UploadFile = File(...),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> EvidenceAttachmentResponse:
    # Stream upload in bounded chunks to prevent unbounded memory buffering.
    chunk_size = 64 * 1024
    chunks: list[bytes] = []
    total_read = 0
    while True:
        chunk = await file.read(chunk_size)
        if not chunk:
            break
        total_read += len(chunk)
        if total_read > MAX_EVIDENCE_BYTES_DEFAULT:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=(
                    f"Evidence file exceeds maximum allowed size "
                    f"({MAX_EVIDENCE_BYTES_DEFAULT} bytes)."
                ),
            )
        chunks.append(chunk)
    data = b"".join(chunks)

    try:
        attachment = await upload_evidence(
            db,
            intake_id,
            auth.user,
            filename=file.filename or "unnamed_evidence",
            content_type=file.content_type or "application/octet-stream",
            data=data,
        )
        return EvidenceAttachmentResponse(
            id=attachment.id,
            intake_id=attachment.intake_id,
            original_filename=attachment.original_filename,
            content_type=attachment.content_type,
            size_bytes=attachment.size_bytes,
            sha256_digest=attachment.sha256_digest,
            uploaded_by_id=attachment.uploaded_by_id,
            uploaded_at=attachment.uploaded_at,
        )
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.get("/{intake_id}/evidence/{attachment_id}/download")
async def download_intake_evidence(
    intake_id: str,
    attachment_id: str,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_read),  # noqa: B008
) -> Response:
    try:
        attachment, content = await download_evidence(db, intake_id, attachment_id, auth.user)
        safe_header_name = (
            attachment.original_filename.replace('"', "")
            .replace("\\", "")
            .replace("\r", "")
            .replace("\n", "")
            .strip()
            or "evidence"
        )
        return Response(
            content=content,
            media_type="application/octet-stream",
            headers={
                "Content-Disposition": f'attachment; filename="{safe_header_name}"',
                "X-Content-Type-Options": "nosniff",
                "Cache-Control": "no-store",
                "X-Evidence-SHA256": attachment.sha256_digest,
            },
        )
    except IntakeError as exc:
        raise _map_error(exc) from exc


@router.get("/{intake_id}/audit", response_model=list[IntakeProcessingEventResponse])
async def get_audit(
    intake_id: str,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_read),  # noqa: B008
) -> list[IntakeProcessingEventResponse]:
    try:
        return await list_intake_events(db, intake_id, auth.user)
    except IntakeError as exc:
        raise _map_error(exc) from exc
