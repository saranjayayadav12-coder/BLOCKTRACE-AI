import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function AdminPage() {
  return (
    <ModulePlaceholder
      eyebrow="System"
      title="Administration"
      description="Platform configuration, access management, and system governance."
      statusMessage="Authentication, RBAC, and administrative controls are not yet implemented."
      emptyTitle="Administration unavailable"
      emptyDescription="User roles, provider status checks, and audit governance controls will be implemented in later phases."
      plannedCapabilities={[
        "Role-based access control (RBAC) management",
        "Provider configuration and quota health overview",
        "Append-only system audit event inspection",
        "Environment and retention policy governance",
      ]}
    />
  );
}
