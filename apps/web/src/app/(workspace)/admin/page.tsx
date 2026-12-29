import { AuthGuard } from "@/components/auth/AuthGuard";
import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function AdminPage() {
  return (
    <AuthGuard requiredPermission="admin:access">
      <ModulePlaceholder
        eyebrow="System"
        title="Administration"
        description="Platform configuration, access management, and system governance."
        statusMessage="Administrative management interfaces are not yet implemented. Access requires the ADMIN role (enforced independently on the backend)."
        emptyTitle="Administration console unavailable"
        emptyDescription="User roles, provider status checks, and audit governance controls will be implemented in later phases."
        plannedCapabilities={[
          "Role-based access control (RBAC) management",
          "Provider configuration and quota health overview",
          "Append-only system audit event inspection",
          "Environment and retention policy governance",
        ]}
      />
    </AuthGuard>
  );
}
