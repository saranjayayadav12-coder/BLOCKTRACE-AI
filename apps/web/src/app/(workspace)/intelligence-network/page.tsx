import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function IntelligenceNetworkPage() {
  return (
    <ModulePlaceholder
      eyebrow="Forensic Intelligence"
      title="Intelligence Network"
      description="Cross-case relationship discovery and shared entity overlap analysis."
      statusMessage="This workspace is not yet implemented."
      emptyTitle="No cross-case relationships available"
      emptyDescription="Cross-investigation wallet and entity overlaps will be computed from persisted PostgreSQL case records once data ingestion is active."
      plannedCapabilities={[
        "Cross-case wallet and transaction overlap queries",
        "Entity cluster linking with explicit confidence indicators",
        "Bounded subgraph visualization",
        "Provenance-preserving node and edge inspection",
      ]}
    />
  );
}
