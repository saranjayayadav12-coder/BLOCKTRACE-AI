import Link from "next/link";
import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function InvestigationsPage() {
  return (
    <ModulePlaceholder
      eyebrow="Investigations"
      title="Investigations"
      description="Investigation management, case discovery, and collaborative forensic workspaces."
      statusMessage="Investigation data will appear when the investigation module is connected."
      emptyTitle="No investigations found"
      emptyDescription="Case records are not yet persisted. No placeholder or synthetic cases are displayed."
      actions={
        <Link
          href="/investigations/new"
          className="inline-flex h-9 items-center justify-center rounded-[var(--bt-radius-md)] bg-[var(--bt-accent-primary)] px-4 text-sm font-medium text-[var(--bt-text-inverse)] transition-colors hover:bg-[var(--bt-accent-primary-hover)]"
        >
          New Investigation
        </Link>
      }
      plannedCapabilities={[
        "Case listing with status, chain, and assignee filters",
        "Case lifecycle transitions and audit history",
        "Linked suspect wallet inventory",
        "Evidence item counts per investigation",
      ]}
    />
  );
}
