"""Versioned, authenticated REST endpoints for Phase 07 Wallet & Transaction Intelligence."""

from apps.api.app.core.provenance import ChainNetwork
from apps.api.app.db.session import get_db_session
from apps.api.app.modules.auth.dependencies import AuthContext, require_permission
from apps.api.app.modules.auth.permissions import Permission
from apps.api.app.modules.blockchain.router import _map_provider_error
from apps.api.app.modules.intelligence.schemas import (
    IndicatorsListResponse,
    InvestigationWalletResponse,
    LinkInvestigationWalletRequest,
    PaginatedCounterpartiesResponse,
    PaginatedTimelineResponse,
    PaginatedTransactionsResponse,
    PaginatedTransfersResponse,
    WalletProfileResponse,
)
from apps.api.app.modules.intelligence.service import (
    get_wallet_profile,
    link_wallet_to_investigation,
    list_investigation_wallets,
    list_wallet_counterparties,
    list_wallet_indicators,
    list_wallet_timeline,
    list_wallet_transactions,
    list_wallet_transfers,
)
from apps.api.app.modules.investigations.service import (
    InvestigationForbiddenError,
    InvestigationNotFoundError,
)
from fastapi import APIRouter, Depends, HTTPException, Query, status
from services.blockchain.errors import BlockchainProviderError
from services.blockchain.registry import BlockchainProviderRegistry, get_blockchain_registry
from sqlalchemy.ext.asyncio import AsyncSession

router = APIRouter(tags=["intelligence"])

_require_intel_read = require_permission(Permission.INTELLIGENCE_READ)
_require_inv_read = require_permission(Permission.INVESTIGATIONS_READ)
_require_inv_write = require_permission(Permission.INVESTIGATIONS_WRITE)


@router.get(
    "/api/v1/intelligence/wallets/{network}/{address}",
    response_model=WalletProfileResponse,
)
async def get_wallet(
    network: ChainNetwork,
    address: str,
    refresh: bool = Query(default=False),
    _auth: AuthContext = Depends(_require_intel_read),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> WalletProfileResponse:
    try:
        profile = await get_wallet_profile(db, registry, network, address, refresh=refresh)
        await db.commit()
        return profile
    except BlockchainProviderError as exc:
        await db.commit()  # persist retrieval failure log
        raise _map_provider_error(exc) from exc


@router.get(
    "/api/v1/intelligence/wallets/{network}/{address}/transactions",
    response_model=PaginatedTransactionsResponse,
)
async def get_wallet_transactions(
    network: ChainNetwork,
    address: str,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(_require_intel_read),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> PaginatedTransactionsResponse:
    try:
        result = await list_wallet_transactions(
            db, registry, network, address, limit=limit, offset=offset
        )
        await db.commit()
        return result
    except BlockchainProviderError as exc:
        await db.commit()
        raise _map_provider_error(exc) from exc


@router.get(
    "/api/v1/intelligence/wallets/{network}/{address}/transfers",
    response_model=PaginatedTransfersResponse,
)
async def get_wallet_transfers(
    network: ChainNetwork,
    address: str,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(_require_intel_read),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> PaginatedTransfersResponse:
    try:
        result = await list_wallet_transfers(
            db, registry, network, address, limit=limit, offset=offset
        )
        await db.commit()
        return result
    except BlockchainProviderError as exc:
        await db.commit()
        raise _map_provider_error(exc) from exc


@router.get(
    "/api/v1/intelligence/wallets/{network}/{address}/counterparties",
    response_model=PaginatedCounterpartiesResponse,
)
async def get_wallet_counterparties(
    network: ChainNetwork,
    address: str,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(_require_intel_read),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> PaginatedCounterpartiesResponse:
    try:
        result = await list_wallet_counterparties(
            db, registry, network, address, limit=limit, offset=offset
        )
        await db.commit()
        return result
    except BlockchainProviderError as exc:
        await db.commit()
        raise _map_provider_error(exc) from exc


@router.get(
    "/api/v1/intelligence/wallets/{network}/{address}/timeline",
    response_model=PaginatedTimelineResponse,
)
async def get_wallet_timeline(
    network: ChainNetwork,
    address: str,
    limit: int = Query(default=25, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    _auth: AuthContext = Depends(_require_intel_read),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> PaginatedTimelineResponse:
    try:
        result = await list_wallet_timeline(
            db, registry, network, address, limit=limit, offset=offset
        )
        await db.commit()
        return result
    except BlockchainProviderError as exc:
        await db.commit()
        raise _map_provider_error(exc) from exc


@router.get(
    "/api/v1/intelligence/wallets/{network}/{address}/indicators",
    response_model=IndicatorsListResponse,
)
async def get_wallet_indicators(
    network: ChainNetwork,
    address: str,
    _auth: AuthContext = Depends(_require_intel_read),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> IndicatorsListResponse:
    try:
        result = await list_wallet_indicators(db, registry, network, address)
        await db.commit()
        return result
    except BlockchainProviderError as exc:
        await db.commit()
        raise _map_provider_error(exc) from exc


@router.post(
    "/api/v1/investigations/{investigation_id}/wallets",
    response_model=InvestigationWalletResponse,
    status_code=status.HTTP_201_CREATED,
)
async def add_investigation_wallet(
    investigation_id: str,
    payload: LinkInvestigationWalletRequest,
    auth: AuthContext = Depends(_require_inv_write),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> InvestigationWalletResponse:
    try:
        result = await link_wallet_to_investigation(
            db, registry, auth.user, investigation_id, payload
        )
        await db.commit()
        return result
    except InvestigationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvestigationForbiddenError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    except BlockchainProviderError as exc:
        await db.commit()
        raise _map_provider_error(exc) from exc


@router.get(
    "/api/v1/investigations/{investigation_id}/wallets",
    response_model=list[InvestigationWalletResponse],
)
async def get_investigation_wallets(
    investigation_id: str,
    auth: AuthContext = Depends(_require_inv_read),  # noqa: B008
    db: AsyncSession = Depends(get_db_session),  # noqa: B008
) -> list[InvestigationWalletResponse]:
    try:
        return await list_investigation_wallets(db, auth.user, investigation_id)
    except InvestigationNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvestigationForbiddenError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
