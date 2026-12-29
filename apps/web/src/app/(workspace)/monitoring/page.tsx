import { ModulePlaceholder } from "@/components/shell/ModulePlaceholder";

export default function MonitoringPage() {
  return (
    <ModulePlaceholder
      eyebrow="Evidence & Reporting"
      title="Monitoring"
      description="Watchlist monitoring and real-time fraud-movement alert management."
      statusMessage="Monitoring workers and alert pipelines are not yet implemented."
      emptyTitle="No active watchlists or alerts"
      emptyDescription="No alerts or background polling jobs are simulated here. Alerts will appear only once real monitoring workers are connected."
      plannedCapabilities={[
        "Suspect wallet watchlist management",
        "Event-driven movement alerts backed by live providers",
        "Alert triage and acknowledgment history",
        "Background job health and retry visibility",
      ]}
    />
  );
}
