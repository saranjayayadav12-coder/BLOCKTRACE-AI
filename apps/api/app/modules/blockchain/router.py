"""Versioned, authenticated REST endpoints for blockchain provider intelligence."""

from apps.api.app.core.provenance import ChainNetwork
from apps.api.app.modules.auth.dependencies import AuthContext, require_permission
from apps.api.app.modules.auth.permissions import Permission
from fastapi import APIRouter, Depends, HTTPException, status
from services.blockchain.errors import (
    BlockchainProviderError,
    InvalidBlockchainIdentifierError,
    ProviderInvalidResponseError,
    ProviderNotConfiguredError,
    ProviderRateLimitError,
    ProviderTimeoutError,
    ProviderUnavailableError,
    ResourceNotFoundError,
    UnsupportedNetworkError,
)
from services.blockchain.models import (
    BitcoinAddressInfo,
    BitcoinTransaction,
    EvmAddressInfo,
    EvmTransaction,
    NormalizedBlock,
    ProviderHealthStatus,
    SupportedNetworkInfo,
)
from services.blockchain.registry import BlockchainProviderRegistry, get_blockchain_registry

router = APIRouter(prefix="/api/v1/blockchain", tags=["blockchain"])

_require_intelligence_read = require_permission(Permission.INTELLIGENCE_READ)


def _map_provider_error(exc: BlockchainProviderError) -> HTTPException:
    if isinstance(exc, (InvalidBlockchainIdentifierError, UnsupportedNetworkError)):
        return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))
    if isinstance(exc, ResourceNotFoundError):
        return HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc))
    if isinstance(exc, ProviderRateLimitError):
        return HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc))
    if isinstance(exc, ProviderTimeoutError):
        return HTTPException(status_code=status.HTTP_504_GATEWAY_TIMEOUT, detail=str(exc))
    if isinstance(exc, ProviderInvalidResponseError):
        return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))
    if isinstance(exc, (ProviderNotConfiguredError, ProviderUnavailableError)):
        return HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc))
    return HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc))


@router.get("/networks", response_model=list[SupportedNetworkInfo])
async def list_networks(
    _auth: AuthContext = Depends(_require_intelligence_read),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> list[SupportedNetworkInfo]:
    """List SIH26183 target networks and their honest configuration state."""
    return registry.list_supported_networks()


@router.get("/providers/health", response_model=list[ProviderHealthStatus])
async def providers_health(
    _auth: AuthContext = Depends(_require_intelligence_read),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> list[ProviderHealthStatus]:
    """Execute live availability probes against configured blockchain providers."""
    return await registry.check_all_providers()


@router.get("/{network}/blocks/latest", response_model=NormalizedBlock)
async def get_latest_block(
    network: ChainNetwork,
    _auth: AuthContext = Depends(_require_intelligence_read),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> NormalizedBlock:
    """Retrieve the latest block for a supported network from its real provider."""
    try:
        if network == ChainNetwork.BITCOIN:
            return await registry.bitcoin.get_latest_block()
        return await registry.evm.get_latest_block(network)
    except BlockchainProviderError as exc:
        raise _map_provider_error(exc) from exc


@router.get(
    "/{network}/addresses/{address}",
    response_model=BitcoinAddressInfo | EvmAddressInfo,
)
async def get_address_info(
    network: ChainNetwork,
    address: str,
    _auth: AuthContext = Depends(_require_intelligence_read),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> BitcoinAddressInfo | EvmAddressInfo:
    """Retrieve real address balance/statistics preserving UTXO vs EVM semantics."""
    try:
        if network == ChainNetwork.BITCOIN:
            return await registry.bitcoin.get_address_info(address)
        return await registry.evm.get_address_info(network, address)
    except BlockchainProviderError as exc:
        raise _map_provider_error(exc) from exc


@router.get(
    "/{network}/transactions/{tx_hash}",
    response_model=BitcoinTransaction | EvmTransaction,
)
async def get_transaction(
    network: ChainNetwork,
    tx_hash: str,
    _auth: AuthContext = Depends(_require_intelligence_read),  # noqa: B008
    registry: BlockchainProviderRegistry = Depends(get_blockchain_registry),  # noqa: B008
) -> BitcoinTransaction | EvmTransaction:
    """Retrieve real transaction details preserving UTXO vs EVM semantics."""
    try:
        if network == ChainNetwork.BITCOIN:
            return await registry.bitcoin.get_transaction(tx_hash)
        return await registry.evm.get_transaction(network, tx_hash)
    except BlockchainProviderError as exc:
        raise _map_provider_error(exc) from exc
