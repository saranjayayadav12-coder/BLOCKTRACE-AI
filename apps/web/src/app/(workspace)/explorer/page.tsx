import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function ExplorerPage() {
  return (
    <ModulePlaceholder
      eyebrow="Forensic Intelligence"
      title="Blockchain Explorer"
      description="Multi-chain wallet, transaction, and block intelligence across EVM networks and Bitcoin."
      statusMessage="Blockchain provider integration is not yet configured."
      emptyTitle="No live blockchain data available"
      emptyDescription="Connect configured provider adapters (Alchemy, Etherscan v2, Blockstream, Blockchair) in a later phase to retrieve LIVE wallet balances and transaction histories."
      plannedCapabilities={[
        "Ethereum, Polygon, BNB Chain, Arbitrum (EVM account model)",
        "Bitcoin (UTXO input/output model)",
        "Normalized transaction and token transfer views",
        "Explicit provenance and retrieval timestamp metadata",
      ]}
    />
  );
}
