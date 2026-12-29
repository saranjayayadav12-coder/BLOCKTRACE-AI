"""Protocol contract for future blockchain provider adapters."""

from typing import Protocol

from apps.api.app.core.provenance import ChainNetwork


class ChainProviderAdapter(Protocol):
    """Conceptual interface decoupling blockchain providers from tracing logic.

    Future concrete adapters (e.g., Alchemy, Etherscan v2, Blockstream, Blockchair)
    will implement only the networks and capabilities they genuinely support.
    """

    @property
    def provider_name(self) -> str: ...

    def supports_network(self, network: ChainNetwork) -> bool: ...
