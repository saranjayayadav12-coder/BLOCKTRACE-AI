"""Versioned REST API routes for Investigation Management."""

from typing import Literal

from apps.api.app.db.session import get_db_session
from apps.api.app.modules.auth.dependencies import AuthContext, require_permission
from apps.api.app.modules.auth.permissions import Permission
from apps.api.app.modules.investigations.lifecycle import (
    InvestigationPriority,
    InvestigationSeverity,
    InvestigationStatus,
)
from apps.api.app.modules.investigations.schemas import (
    AssignInvestigationRequest,
    ChangeStatusRequest,
    CloseInvestigationRequest,
    CreateInvestigationRequest,
    InvestigationAuditEventResponse,
    InvestigationListResponse,
    InvestigationResponse,
    ReopenInvestigationRequest,
    UpdateInvestigationRequest,
    UserSummary,
)
from apps.api.app.modules.investigations.service import (
    InvalidAssigneeError,
    InvestigationConflictError,
    InvestigationError,
    InvestigationForbiddenError,
    InvestigationNotFoundError,
    assign_investigation,
    change_investigation_status,
    close_investigation,
    create_investigation,
    get_investigation_or_raise,
    list_assignable_users,
    list_audit_events,
    list_investigations,
    reopen_investigation,
    serialize_investigation,
    update_investigation,
)
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(prefix="/api/v1/investigations", tags=["investigations"])

_require_read = require_permission(Permission.INVESTIGATIONS_READ)
_require_write_csrf = require_permission(Permission.INVESTIGATIONS_WRITE, csrf_protected=True)
_require_assign_csrf = require_permission(Permission.INVESTIGATIONS_ASSIGN, csrf_protected=True)
_require_assign_read = require_permission(Permission.INVESTIGATIONS_ASSIGN)
_require_close_csrf = require_permission(Permission.INVESTIGATIONS_CLOSE, csrf_protected=True)
_require_reopen_csrf = require_permission(Permission.INVESTIGATIONS_REOPEN, csrf_protected=True)


def _map_domain_error(exc: InvestigationError) -> HTTPException:
    if isinstance(exc, InvestigationNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, InvestigationForbiddenError):
        return HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc))
    if isinstance(exc, InvestigationConflictError):
        return HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc))
    if isinstance(exc, InvalidAssigneeError):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/assignable-users", response_model=list[UserSummary])
async def get_assignable_users(
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    _auth: AuthContext = Depends(_require_assign_read),  # noqa: B008
) -> list[UserSummary]:
    """List active investigator accounts eligible for assignment (ADMIN)."""
    return await list_assignable_users(db)


@router.post("", response_model=InvestigationResponse, status_code=status.HTTP_201_CREATED)
async def create(
    payload: CreateInvestigationRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> InvestigationResponse:
    try:
        investigation = await create_investigation(db, auth.user, payload)
        result = await serialize_investigation(db, investigation)
        await db.commit()
        return result
    except InvestigationError as exc:
        raise _map_domain_error(exc) from exc


@router.get("", response_model=InvestigationListResponse)
async def list_all(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    search: str | None = Query(default=None, max_length=120),
    status_filter: InvestigationStatus | None = Query(default=None, alias="status"),  # noqa: B008
    severity: InvestigationSeverity | None = Query(default=None),  # noqa: B008
    priority: InvestigationPriority | None = Query(default=None),  # noqa: B008
    assigned_to_id: str | None = Query(default=None, max_length=36),
    sort_by: Literal[
        "created_at", "updated_at", "title", "reference_id", "severity", "priority", "status"
    ] = Query(default="created_at"),
    sort_dir: Literal["asc", "desc"] = Query(default="desc"),
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_read),  # noqa: B008
) -> InvestigationListResponse:
    return await list_investigations(
        db,
        auth.user,
        page=page,
        page_size=page_size,
        search=search,
        status_filter=status_filter,
        severity_filter=severity,
        priority_filter=priority,
        assigned_to_id=assigned_to_id,
        sort_by=sort_by,
        sort_dir=sort_dir,
    )


@router.get("/{investigation_id}", response_model=InvestigationResponse)
async def get_detail(
    investigation_id: str,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_read),  # noqa: B008
) -> InvestigationResponse:
    try:
        investigation = await get_investigation_or_raise(db, investigation_id, auth.user)
        return await serialize_investigation(db, investigation)
    except InvestigationError as exc:
        raise _map_domain_error(exc) from exc


@router.patch("/{investigation_id}", response_model=InvestigationResponse)
async def update(
    investigation_id: str,
    payload: UpdateInvestigationRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> InvestigationResponse:
    try:
        investigation = await update_investigation(db, investigation_id, auth.user, payload)
        result = await serialize_investigation(db, investigation)
        await db.commit()
        return result
    except InvestigationError as exc:
        raise _map_domain_error(exc) from exc


@router.post("/{investigation_id}/assign", response_model=InvestigationResponse)
async def assign(
    investigation_id: str,
    payload: AssignInvestigationRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_assign_csrf),  # noqa: B008
) -> InvestigationResponse:
    try:
        investigation = await assign_investigation(
            db,
            investigation_id,
            auth.user,
            payload.assigned_to_id,
            expected_version=payload.version,
        )
        result = await serialize_investigation(db, investigation)
        await db.commit()
        return result
    except InvestigationError as exc:
        raise _map_domain_error(exc) from exc


@router.post("/{investigation_id}/status", response_model=InvestigationResponse)
async def change_status(
    investigation_id: str,
    payload: ChangeStatusRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_write_csrf),  # noqa: B008
) -> InvestigationResponse:
    try:
        investigation = await change_investigation_status(
            db,
            investigation_id,
            auth.user,
            payload.status,
            expected_version=payload.version,
        )
        result = await serialize_investigation(db, investigation)
        await db.commit()
        return result
    except InvestigationError as exc:
        raise _map_domain_error(exc) from exc


@router.post("/{investigation_id}/close", response_model=InvestigationResponse)
async def close(
    investigation_id: str,
    payload: CloseInvestigationRequest,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_close_csrf),  # noqa: B008
) -> InvestigationResponse:
    try:
        investigation = await close_investigation(
            db,
            investigation_id,
            auth.user,
            payload.closure_reason,
            expected_version=payload.version,
        )
        result = await serialize_investigation(db, investigation)
        await db.commit()
        return result
    except InvestigationError as exc:
        raise _map_domain_error(exc) from exc


@router.post("/{investigation_id}/reopen", response_model=InvestigationResponse)
async def reopen(
    investigation_id: str,
    payload: ReopenInvestigationRequest | None = None,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_reopen_csrf),  # noqa: B008
) -> InvestigationResponse:
    try:
        investigation = await reopen_investigation(
            db,
            investigation_id,
            auth.user,
            expected_version=payload.version if payload else None,
        )
        result = await serialize_investigation(db, investigation)
        await db.commit()
        return result
    except InvestigationError as exc:
        raise _map_domain_error(exc) from exc


@router.get("/{investigation_id}/audit", response_model=list[InvestigationAuditEventResponse])
async def get_audit(
    investigation_id: str,
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    auth: AuthContext = Depends(_require_read),  # noqa: B008
) -> list[InvestigationAuditEventResponse]:
    try:
        return await list_audit_events(db, investigation_id, auth.user)
    except InvestigationError as exc:
        raise _map_domain_error(exc) from exc
