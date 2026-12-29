import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function DashboardPage() {
  return (
    <ModulePlaceholder
      eyebrow="Command Center"
      title="Command Center"
      description="Central entry point for investigators overseeing blockchain fraud investigations."
      statusMessage="Dashboard metrics and activity feeds are not connected yet. No statistics or alerts are fabricated."
      emptyTitle="No records available"
      emptyDescription="Investigation data will appear when the investigation, blockchain, and monitoring modules are connected to PostgreSQL."
      plannedCapabilities={[
        "Persisted investigation counts and case queue",
        "Recent verified blockchain provider sync status",
        "Active watchlist alert summary",
        "Quick entry into new case intake",
      ]}
    />
  );
}
