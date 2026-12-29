import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function FundFlowPage() {
  return (
    <ModulePlaceholder
      eyebrow="Forensic Intelligence"
      title="Fund Flow Intelligence"
      description="Bounded multi-hop fund tracing and transaction-flow analysis."
      statusMessage="This workspace is not yet implemented."
      emptyTitle="No trace graphs available"
      emptyDescription="Fund-flow tracing will construct directed paths strictly from retrieved blockchain transactions using bounded hop and node limits."
      plannedCapabilities={[
        "Multi-hop forward and backward tracing jobs",
        "EVM transfer and Bitcoin UTXO change-heuristic handling",
        "Bounded fan-out limits preventing super-node explosion",
        "Interactive evidence-linked path inspection",
      ]}
    />
  );
}
