import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function ExchangeIntelligencePage() {
  return (
    <ModulePlaceholder
      eyebrow="Forensic Intelligence"
      title="Exchange Intelligence"
      description="Evidence-backed cryptocurrency exchange attribution and VASP intelligence."
      statusMessage="Attribution data sources are not yet configured. Unverified labels are never treated as confirmed ownership."
      emptyTitle="No attribution records available"
      emptyDescription="Every future attribution entry will include its source, retrieval timestamp, backend-supplied confidence, and documented limitations."
      bannerKind="unverified_attribution"
      plannedCapabilities={[
        "Structured exchange deposit and hot-wallet label registry",
        "VERIFIED vs INFERRED attribution distinction",
        "Source citation and retrieval timestamp tracking",
        "Explicit limitations preventing false ownership claims",
      ]}
    />
  );
}
