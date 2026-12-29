"""Blockchain Data Acquisition domain boundary.

Not yet implemented. Houses provider adapters separating:
- EVM account-based chains (ethereum, polygon, bsc, arbitrum)
- Bitcoin UTXO-based chain (bitcoin)

Provider adapters must never leak vendor-specific schemas into tracing logic.
"""
