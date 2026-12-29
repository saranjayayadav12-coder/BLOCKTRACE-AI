import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function EvidenceVaultPage() {
  return (
    <ModulePlaceholder
      eyebrow="Evidence & Reporting"
      title="Evidence Vault"
      description="Digital evidence preservation, SHA-256 hashing, and chain-of-custody tracking."
      statusMessage="Object storage (MinIO/S3) is not yet connected at runtime. Evidence uploads are not implemented."
      emptyTitle="No evidence items stored"
      emptyDescription="Future evidence artifacts will be hashed on ingestion, stored privately outside the web root, and tracked with append-only custody events."
      plannedCapabilities={[
        "SHA-256 digest generation and deterministic re-verification",
        "Private S3-compatible object storage integration",
        "Append-only chain-of-custody audit log",
        "Strict separation of raw snapshots from analytical hypotheses",
      ]}
    />
  );
}
