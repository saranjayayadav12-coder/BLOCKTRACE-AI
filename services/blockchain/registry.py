"""Provider registry mapping target ChainNetworks to concrete adapters."""

from apps.api.app.core.config import Settings, get_settings
from apps.api.app.core.provenance import ChainModel, ChainNetwork, ProvenanceStatus

from services.blockchain.alchemy_evm import EVM_CHAIN_CONFIG, AlchemyEvmAdapter
from services.blockchain.blockstream import BlockstreamBitcoinAdapter
from services.blockchain.models import ProviderHealthStatus, SupportedNetworkInfo


class BlockchainProviderRegistry:
    """Centralized factory & registry for configured blockchain provider adapters."""

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self.bitcoin = BlockstreamBitcoinAdapter(
            base_url=settings.blockstream_api_base_url,
            enabled=settings.blockstream_enabled,
            timeout_seconds=settings.blockchain_request_timeout_seconds,
            max_retries=settings.blockchain_max_retries,
            max_response_bytes=settings.blockchain_max_response_bytes,
        )
        self.evm = AlchemyEvmAdapter(
            api_key=settings.alchemy_api_key.get_secret_value()
            if settings.alchemy_api_key
            else None,
            enabled=settings.alchemy_enabled,
            timeout_seconds=settings.blockchain_request_timeout_seconds,
            max_retries=settings.blockchain_max_retries,
            max_response_bytes=settings.blockchain_max_response_bytes,
        )

    def list_supported_networks(self) -> list[SupportedNetworkInfo]:
        """Return honest configuration status for every SIH26183 target network."""
        btc_configured = self.bitcoin.is_configured
        items: list[SupportedNetworkInfo] = [
            SupportedNetworkInfo(
                network=ChainNetwork.BITCOIN,
                chain_model=ChainModel.BITCOIN_UTXO,
                native_symbol="BTC",
                chain_id=None,
                provider_name=self.bitcoin.provider_name,
                enabled=self._settings.blockstream_enabled,
                configured=btc_configured,
                provenance_status=(
                    ProvenanceStatus.LIVE if btc_configured else ProvenanceStatus.UNAVAILABLE
                ),
                status_detail=(
                    "Public Esplora REST endpoint configured (rate-limited, no API key required)."
                    if btc_configured
                    else "Blockstream provider disabled (BLOCKSTREAM_ENABLED=false)."
                ),
            )
        ]

        evm_configured = self.evm.is_configured
        for network, (_, chain_id, symbol) in EVM_CHAIN_CONFIG.items():
            items.append(
                SupportedNetworkInfo(
                    network=network,
                    chain_model=ChainModel.EVM_ACCOUNT,
                    native_symbol=symbol,
                    chain_id=chain_id,
                    provider_name=self.evm.provider_name,
                    enabled=self._settings.alchemy_enabled,
                    configured=evm_configured,
                    provenance_status=(
                        ProvenanceStatus.LIVE if evm_configured else ProvenanceStatus.UNAVAILABLE
                    ),
                    status_detail=(
                        f"Alchemy JSON-RPC configured (chain_id={chain_id})."
                        if evm_configured
                        else "ALCHEMY_API_KEY not configured."
                    ),
                )
            )
        return items

    async def check_all_providers(self) -> list[ProviderHealthStatus]:
        """Run actual connectivity probes across Bitcoin and all EVM target networks."""
        statuses: list[ProviderHealthStatus] = [await self.bitcoin.check_health()]
        for network in EVM_CHAIN_CONFIG:
            statuses.append(await self.evm.check_health(network))
        return statuses


def get_blockchain_registry() -> BlockchainProviderRegistry:
    """FastAPI dependency returning a registry built from runtime settings."""
    return BlockchainProviderRegistry(get_settings())
