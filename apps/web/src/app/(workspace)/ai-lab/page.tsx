import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function AiLabPage() {
  return (
    <ModulePlaceholder
      eyebrow="Forensic Intelligence"
      title="AI Investigation Lab"
      description="Evidence-grounded AI investigation orchestration and structured hypothesis review."
      statusMessage="LLM provider integration and tool-calling agents are not yet implemented."
      emptyTitle="No AI investigation runs available"
      emptyDescription="AI agents will operate strictly on retrieved investigation evidence, preserve provenance tags, and never invent hashes, addresses, or exchange identities."
      plannedCapabilities={[
        "Scoped read-only forensic tool execution",
        "Schema-validated structured outputs with evidence IDs",
        "Persisted execution logs for investigator replay",
        "Explicit INFERRED labeling for all analytical hypotheses",
      ]}
    />
  );
}
