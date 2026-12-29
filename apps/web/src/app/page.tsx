import Link from "next/link";
import {
  Badge,
  Button,
  Card,
  ConfidenceIndicator,
  Divider,
  IntegrityStateBanner,
  MetricDisplay,
  PageContainer,
  Panel,
  ProvenanceBadge,
  ResponsiveGrid,
  SectionHeader,
  StatusIndicator,
} from "@blocktrace/ui";

export default function HomePage() {
  return (
    <PageContainer className="space-y-8">
      <header className="space-y-4">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="accent">PHASE 02 — DESIGN SYSTEM</Badge>
          <ProvenanceBadge status="UNAVAILABLE" />
        </div>
        <div className="space-y-2">
          <h1 className="text-3xl font-semibold tracking-tight text-bt-text-primary sm:text-4xl">
            BLOCKTRACE AI
          </h1>
          <p className="max-w-2xl text-sm leading-relaxed text-bt-text-secondary sm:text-base">
            Forensic visual foundation for the SIH26183 blockchain forensics and
            financial-crime intelligence platform. Operational dashboards, case
            workflows, blockchain integrations, and AI agents are not implemented
            at this stage.
          </p>
          <div className="pt-2">
            <Link
              href="/dashboard"
              className="inline-flex h-9 items-center justify-center rounded-[var(--bt-radius-md)] bg-[var(--bt-accent-primary)] px-4 text-sm font-medium text-[var(--bt-text-inverse)] transition-colors hover:bg-[var(--bt-accent-primary-hover)]"
            >
              Open Command Center Shell
            </Link>
          </div>
        </div>
      </header>

      <Divider />

      <section className="space-y-4" aria-labelledby="provenance-heading">
        <SectionHeader
          eyebrow="Zero-Fabrication Contract"
          title="Canonical Provenance Classifications"
          description="Every future data point, attribution, and AI hypothesis must carry an explicit provenance badge distinguishing evidence from inference."
        />
        <div className="flex flex-wrap items-center gap-2.5">
          <ProvenanceBadge status="LIVE" />
          <ProvenanceBadge status="VERIFIED" />
          <ProvenanceBadge status="INFERRED" />
          <ProvenanceBadge status="DEMONSTRATION" />
          <ProvenanceBadge status="UNAVAILABLE" />
        </div>
        <IntegrityStateBanner
          kind="empty"
          detail="Neutral design-system preview. No live blockchain data, statistics, wallet addresses, or investigation records are loaded."
        />
      </section>

      <section className="space-y-4" aria-labelledby="primitives-heading">
        <SectionHeader
          eyebrow="Shared UI Package (@blocktrace/ui)"
          title="Neutral Component Primitives"
          description="Unavailable values render explicitly as Unavailable — never as fabricated zeros."
        />
        <ResponsiveGrid columns={3}>
          <MetricDisplay
            label="Active Investigations"
            value={null}
            supportingText="Database not connected in design preview"
            badge={<ProvenanceBadge status="UNAVAILABLE" />}
          />
          <MetricDisplay
            label="Exchange Attributions"
            value={null}
            supportingText="Provider integrations not yet implemented"
            badge={<ProvenanceBadge status="UNAVAILABLE" />}
          />
          <Card className="flex flex-col justify-between gap-3">
            <p className="text-xs font-medium text-bt-text-muted">Backend Confidence Slot</p>
            <ConfidenceIndicator score={null} />
            <p className="text-xs text-bt-text-muted">
              UI never calculates or invents confidence scores.
            </p>
          </Card>
        </ResponsiveGrid>

        <Panel
          title="Interactive Controls & Status Indicators"
          description="Accessible dark-terminal controls with visible keyboard focus rings."
        >
          <div className="flex flex-wrap items-center gap-3">
            <Button variant="primary">Primary Action</Button>
            <Button variant="secondary">Secondary</Button>
            <Button variant="ghost">Ghost</Button>
            <Button variant="danger">Destructive</Button>
            <StatusIndicator state="idle" label="Idle / Unconfigured" />
          </div>
        </Panel>
      </section>
    </PageContainer>
  );
}
