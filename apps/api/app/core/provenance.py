"""Canonical provenance and blockchain model enums shared across domains."""

from enum import StrEnum


class ProvenanceStatus(StrEnum):
    """Required provenance tag on blockchain, analytics, and AI outputs."""

    LIVE = "LIVE"
    VERIFIED = "VERIFIED"
    INFERRED = "INFERRED"
    DEMONSTRATION = "DEMONSTRATION"
    UNAVAILABLE = "UNAVAILABLE"


class ChainNetwork(StrEnum):
    """Target networks for SIH26183. Presence here does not mean integrated."""

    ETHEREUM = "ethereum"
    BITCOIN = "bitcoin"
    POLYGON = "polygon"
    BSC = "bsc"
    ARBITRUM = "arbitrum"


class ChainModel(StrEnum):
    """Fundamental transaction model classification."""

    EVM_ACCOUNT = "EVM_ACCOUNT"
    BITCOIN_UTXO = "BITCOIN_UTXO"


CHAIN_MODELS: dict[ChainNetwork, ChainModel] = {
    ChainNetwork.ETHEREUM: ChainModel.EVM_ACCOUNT,
    ChainNetwork.POLYGON: ChainModel.EVM_ACCOUNT,
    ChainNetwork.BSC: ChainModel.EVM_ACCOUNT,
    ChainNetwork.ARBITRUM: ChainModel.EVM_ACCOUNT,
    ChainNetwork.BITCOIN: ChainModel.BITCOIN_UTXO,
}
