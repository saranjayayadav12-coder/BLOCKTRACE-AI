"""Structured, credential-safe errors for blockchain provider adapters."""


class BlockchainProviderError(RuntimeError):
    """Base error for blockchain provider failures (never includes secrets)."""

    def __init__(self, message: str, *, provider: str | None = None) -> None:
        super().__init__(message)
        self.provider = provider


class UnsupportedNetworkError(BlockchainProviderError):
    """Raised when a network is not supported by the selected provider."""


class ProviderNotConfiguredError(BlockchainProviderError):
    """Raised when a provider requires credentials or enablement that are missing."""


class InvalidBlockchainIdentifierError(BlockchainProviderError):
    """Raised when an address or transaction hash fails network-specific format rules."""


class ResourceNotFoundError(BlockchainProviderError):
    """Raised when a block, address, or transaction does not exist on-chain."""


class ProviderRateLimitError(BlockchainProviderError):
    """Raised when an external provider returns HTTP 429 or rate-limit rejection."""


class ProviderTimeoutError(BlockchainProviderError):
    """Raised when an external provider request exceeds its configured timeout."""


class ProviderUnavailableError(BlockchainProviderError):
    """Raised when a provider cannot be reached or returns HTTP 5xx."""


class ProviderInvalidResponseError(BlockchainProviderError):
    """Raised when a provider returns malformed, oversized, or inconsistent data."""
