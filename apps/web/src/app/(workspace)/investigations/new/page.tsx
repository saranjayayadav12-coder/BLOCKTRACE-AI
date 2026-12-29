import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function NewInvestigationPage() {
  return (
    <ModulePlaceholder
      eyebrow="Investigations / Intake"
      title="New Investigation"
      description="Structured victim complaint and suspect wallet intake entry point."
      statusMessage="The investigation intake workflow is not yet implemented."
      emptyTitle="Intake workflow unavailable"
      emptyDescription="Case creation, address validation, and complaint preservation will be implemented in the investigation intake phase. Do not submit private keys or seed phrases."
      plannedCapabilities={[
        "Validated victim complaint metadata capture",
        "Per-chain suspect wallet address validation (EVM & Bitcoin)",
        "Explicit warning preventing private-key or seed-phrase submission",
        "Initial SHA-256 intake record preservation",
      ]}
    />
  );
}
