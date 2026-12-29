import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function ReportsPage() {
  return (
    <ModulePlaceholder
      eyebrow="Evidence & Reporting"
      title="Reports"
      description="Reproducible forensic reporting and investigation replay artifacts."
      statusMessage="Report generation is not yet implemented."
      emptyTitle="No forensic reports available"
      emptyDescription="Generated reports will cite verifiable evidence identifiers, SHA-256 digests, and explicit provenance classifications."
      plannedCapabilities={[
        "Structured forensic report generation",
        "Evidence ID and snapshot hash citations",
        "Clear separation of VERIFIED facts and INFERRED hypotheses",
        "Deterministic investigation replay references",
      ]}
    />
  );
}
