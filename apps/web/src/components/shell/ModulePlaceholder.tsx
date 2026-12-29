import type { ProvenanceStatus } from "@blocktrace/shared-types";
import {
  Badge,
  EmptyState,
  IntegrityStateBanner,
  PageContainer,
  Panel,
  ProvenanceBadge,
  SectionHeader,
} from "@blocktrace/ui";
import type { ReactNode } from "react";

interface ModulePlaceholderProps {
  eyebrow: string;
  title: string;
  description: string;
  statusMessage: string;
  emptyTitle: string;
  emptyDescription: string;
  provenance?: ProvenanceStatus;
  bannerKind?: "empty" | "loading" | "api_failure" | "partial_data" | "unverified_attribution" | "stale_data" | "demonstration";
  plannedCapabilities?: string[];
  actions?: ReactNode;
}

/**
 * Reusable Server Component for unimplemented workspace routes.
 * Enforces the Zero-Fabrication Contract: neutral structure, explicit
 * UNAVAILABLE status, and zero fabricated metrics or records.
 */
export function ModulePlaceholder({
  eyebrow,
  title,
  description,
  statusMessage,
  emptyTitle,
  emptyDescription,
  provenance = "UNAVAILABLE",
  bannerKind = "empty",
  plannedCapabilities = [],
  actions,
}: ModulePlaceholderProps) {
  return (
    <PageContainer className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="neutral">{eyebrow}</Badge>
        <ProvenanceBadge status={provenance} />
      </div>

      <SectionHeader title={title} description={description} actions={actions} />

      <IntegrityStateBanner kind={bannerKind} detail={statusMessage} />

      <EmptyState title={emptyTitle} description={emptyDescription} />

      {plannedCapabilities.length > 0 ? (
        <Panel
          title="Planned Module Scope"
          description="Structural outline only — none of the capabilities below are active yet."
        >
          <ul className="grid gap-2 text-xs text-[var(--bt-text-secondary)] sm:grid-cols-2">
            {plannedCapabilities.map((item) => (
              <li
                key={item}
                className="flex items-start gap-2 rounded-[var(--bt-radius-md)] border border-[var(--bt-border-subtle)] bg-[var(--bt-surface-muted)] px-3 py-2"
              >
                <span aria-hidden="true" className="font-mono text-[var(--bt-text-muted)]">
                  —
                </span>
                <span>{item}</span>
              </li>
            ))}
          </ul>
        </Panel>
      ) : null}
    </PageContainer>
  );
}
