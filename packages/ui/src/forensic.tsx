import type { ChainNetwork, ProvenanceStatus } from "@blocktrace/shared-types";
import type { ReactNode } from "react";
import { cn } from "./lib/cn";

/**
 * Canonical display metadata for data provenance statuses.
 * Single source of truth mirroring apps/api/app/core/provenance.py.
 */
export const PROVENANCE_LABELS: Record<
  ProvenanceStatus,
  { label: string; description: string; symbol: string }
> = {
  LIVE: {
    label: "LIVE",
    description: "Retrieved directly from a live blockchain provider.",
    symbol: "●",
  },
  VERIFIED: {
    label: "VERIFIED",
    description: "Supported by a reliable, documented source.",
    symbol: "✓",
  },
  INFERRED: {
    label: "INFERRED",
    description: "Derived from analytical rules or AI; subject to uncertainty.",
    symbol: "△",
  },
  DEMONSTRATION: {
    label: "DEMONSTRATION",
    description: "Synthetic data explicitly marked for demonstration or tests.",
    symbol: "◇",
  },
  UNAVAILABLE: {
    label: "UNAVAILABLE",
    description: "Required provider or service is currently unreachable or unconfigured.",
    symbol: "—",
  },
};

const PROVENANCE_STYLES: Record<ProvenanceStatus, string> = {
  LIVE: "border-[var(--bt-provenance-live)]/40 bg-[var(--bt-provenance-live-bg)] text-[var(--bt-provenance-live)]",
  VERIFIED:
    "border-[var(--bt-provenance-verified)]/40 bg-[var(--bt-provenance-verified-bg)] text-[var(--bt-provenance-verified)]",
  INFERRED:
    "border-[var(--bt-provenance-inferred)]/40 bg-[var(--bt-provenance-inferred-bg)] text-[var(--bt-provenance-inferred)]",
  DEMONSTRATION:
    "border-[var(--bt-provenance-demo)]/40 bg-[var(--bt-provenance-demo-bg)] text-[var(--bt-provenance-demo)]",
  UNAVAILABLE:
    "border-[var(--bt-provenance-unavailable)]/40 bg-[var(--bt-provenance-unavailable-bg)] text-[var(--bt-provenance-unavailable)]",
};

export interface ProvenanceBadgeProps {
  status: ProvenanceStatus;
  className?: string;
}

export function ProvenanceBadge({ status, className }: ProvenanceBadgeProps) {
  const meta = PROVENANCE_LABELS[status];
  return (
    <span
      title={meta.description}
      aria-label={`Provenance: ${meta.label}. ${meta.description}`}
      className={cn(
        "inline-flex items-center gap-1 rounded-[var(--bt-radius-sm)] border px-2 py-0.5 font-mono text-[10px] font-semibold uppercase tracking-wider",
        PROVENANCE_STYLES[status],
        className,
      )}
    >
      <span aria-hidden="true">{meta.symbol}</span>
      <span>{meta.label}</span>
    </span>
  );
}

export interface ConfidenceIndicatorProps {
  /** Backend-supplied confidence score in [0, 1]. Pass null if unavailable. */
  score: number | null | undefined;
  source?: string;
  className?: string;
}

/**
 * Renders a backend-supplied confidence score. Never calculates or invents scores.
 */
export function ConfidenceIndicator({ score, source, className }: ConfidenceIndicatorProps) {
  if (score === null || score === undefined || Number.isNaN(score)) {
    return (
      <span className={cn("font-mono text-xs text-[var(--bt-provenance-unavailable)]", className)}>
        Confidence: Unavailable
      </span>
    );
  }
  const clamped = Math.min(1, Math.max(0, score));
  const percent = Math.round(clamped * 100);
  const barColor =
    clamped >= 0.8
      ? "bg-[var(--bt-status-success)]"
      : clamped >= 0.5
        ? "bg-[var(--bt-status-warning)]"
        : "bg-[var(--bt-status-critical)]";

  return (
    <div
      className={cn("inline-flex items-center gap-2", className)}
      title={source ? `Supplied by ${source}` : "Backend-supplied confidence value"}
    >
      <div
        role="progressbar"
        aria-label="Backend-supplied confidence"
        aria-valuenow={percent}
        aria-valuemin={0}
        aria-valuemax={100}
        className="h-1.5 w-16 overflow-hidden rounded-full bg-[var(--bt-surface-overlay)]"
      >
        <div className={cn("h-full rounded-full", barColor)} style={{ width: `${percent}%` }} />
      </div>
      <span className="font-mono text-xs text-[var(--bt-text-secondary)]">{percent}%</span>
    </div>
  );
}

export interface EvidenceReferenceProps {
  evidenceId: string;
  source?: string;
  className?: string;
}

export function EvidenceReference({ evidenceId, source, className }: EvidenceReferenceProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1.5 rounded-[var(--bt-radius-sm)] border border-[var(--bt-border-default)] bg-[var(--bt-bg-secondary)] px-2 py-0.5 font-mono text-[11px] text-[var(--bt-text-secondary)]",
        className,
      )}
    >
      <span className="text-[var(--bt-accent-secondary)]">EV</span>
      <span className="text-[var(--bt-text-primary)]">{evidenceId}</span>
      {source ? <span className="text-[var(--bt-text-muted)]">({source})</span> : null}
    </span>
  );
}

function shortenHex(value: string, head = 6, tail = 4): string {
  if (value.length <= head + tail + 3) {
    return value;
  }
  return `${value.slice(0, head)}…${value.slice(-tail)}`;
}

export interface WalletAddressProps {
  address: string | null | undefined;
  shorten?: boolean;
  className?: string;
}

export function WalletAddress({ address, shorten = true, className }: WalletAddressProps) {
  if (!address) {
    return (
      <span className={cn("font-mono text-xs text-[var(--bt-provenance-unavailable)]", className)}>
        Address unavailable
      </span>
    );
  }
  return (
    <code
      title={address}
      className={cn(
        "rounded-[var(--bt-radius-sm)] bg-[var(--bt-surface-muted)] px-1.5 py-0.5 font-mono text-[13px] text-[var(--bt-text-primary)]",
        className,
      )}
    >
      {shorten ? shortenHex(address, 8, 6) : address}
    </code>
  );
}

export interface TransactionHashProps {
  hash: string | null | undefined;
  shorten?: boolean;
  className?: string;
}

export function TransactionHash({ hash, shorten = true, className }: TransactionHashProps) {
  if (!hash) {
    return (
      <span className={cn("font-mono text-xs text-[var(--bt-provenance-unavailable)]", className)}>
        Hash unavailable
      </span>
    );
  }
  return (
    <code
      title={hash}
      className={cn(
        "rounded-[var(--bt-radius-sm)] bg-[var(--bt-surface-muted)] px-1.5 py-0.5 font-mono text-[13px] text-[var(--bt-accent-primary)]",
        className,
      )}
    >
      {shorten ? shortenHex(hash, 10, 8) : hash}
    </code>
  );
}

const NETWORK_NAMES: Record<ChainNetwork, string> = {
  ethereum: "Ethereum",
  bitcoin: "Bitcoin",
  polygon: "Polygon",
  bsc: "BNB Chain",
  arbitrum: "Arbitrum",
};

export interface NetworkLabelProps {
  network: ChainNetwork;
  className?: string;
}

export function NetworkLabel({ network, className }: NetworkLabelProps) {
  return (
    <span
      className={cn(
        "inline-flex items-center rounded-[var(--bt-radius-sm)] border border-[var(--bt-border-default)] bg-[var(--bt-surface-elevated)] px-2 py-0.5 font-mono text-[11px] font-medium text-[var(--bt-text-primary)]",
        className,
      )}
    >
      {NETWORK_NAMES[network]}
    </span>
  );
}

export interface TimestampDisplayProps {
  /** ISO-8601 UTC timestamp string supplied by backend. */
  isoTimestamp: string | null | undefined;
  className?: string;
}

export function TimestampDisplay({ isoTimestamp, className }: TimestampDisplayProps) {
  if (!isoTimestamp) {
    return (
      <span className={cn("font-mono text-xs text-[var(--bt-provenance-unavailable)]", className)}>
        Time unavailable
      </span>
    );
  }
  return (
    <time
      dateTime={isoTimestamp}
      title={isoTimestamp}
      className={cn("font-mono text-xs text-[var(--bt-text-secondary)]", className)}
    >
      {isoTimestamp.replace("T", " ").replace("+00:00", " UTC")}
    </time>
  );
}

export interface AmountDisplayProps {
  amount: string | number | null | undefined;
  assetSymbol?: string;
  className?: string;
}

export function AmountDisplay({ amount, assetSymbol, className }: AmountDisplayProps) {
  if (amount === null || amount === undefined) {
    return (
      <span className={cn("font-mono text-xs text-[var(--bt-provenance-unavailable)]", className)}>
        Amount unavailable
      </span>
    );
  }
  return (
    <span className={cn("font-mono text-[13px] font-medium text-[var(--bt-text-primary)]", className)}>
      {amount}
      {assetSymbol ? <span className="ml-1 text-[var(--bt-text-muted)]">{assetSymbol}</span> : null}
    </span>
  );
}

export type IntegrityBannerKind =
  | "loading"
  | "empty"
  | "api_failure"
  | "partial_data"
  | "unverified_attribution"
  | "stale_data"
  | "demonstration";

const INTEGRITY_CONFIG: Record<
  IntegrityBannerKind,
  { label: string; tone: string }
> = {
  loading: {
    label: "Retrieving data — no placeholder values are displayed",
    tone: "border-[var(--bt-border-default)] bg-[var(--bt-surface-elevated)] text-[var(--bt-text-secondary)]",
  },
  empty: {
    label: "No verified records returned",
    tone: "border-[var(--bt-border-default)] bg-[var(--bt-bg-secondary)] text-[var(--bt-text-secondary)]",
  },
  api_failure: {
    label: "Upstream provider unavailable — existing records preserved",
    tone: "border-[var(--bt-status-critical)]/40 bg-[var(--bt-status-critical-bg)] text-[var(--bt-status-critical)]",
  },
  partial_data: {
    label: "Partial data retrieved — some providers or hops did not complete",
    tone: "border-[var(--bt-status-warning)]/40 bg-[var(--bt-status-warning-bg)] text-[var(--bt-status-warning)]",
  },
  unverified_attribution: {
    label: "Attribution unverified — do not treat as confirmed ownership",
    tone: "border-[var(--bt-provenance-inferred)]/40 bg-[var(--bt-provenance-inferred-bg)] text-[var(--bt-provenance-inferred)]",
  },
  stale_data: {
    label: "Cached snapshot may be stale relative to chain tip",
    tone: "border-[var(--bt-status-info)]/40 bg-[var(--bt-status-info-bg)] text-[var(--bt-status-info)]",
  },
  demonstration: {
    label: "DEMONSTRATION MODE — synthetic records, not live blockchain intelligence",
    tone: "border-[var(--bt-provenance-demo)]/45 bg-[var(--bt-provenance-demo-bg)] text-[var(--bt-provenance-demo)]",
  },
};

export interface IntegrityStateBannerProps {
  kind: IntegrityBannerKind;
  detail?: string;
  action?: ReactNode;
  className?: string;
}

export function IntegrityStateBanner({
  kind,
  detail,
  action,
  className,
}: IntegrityStateBannerProps) {
  const cfg = INTEGRITY_CONFIG[kind];
  return (
    <div
      role={kind === "api_failure" ? "alert" : "status"}
      className={cn(
        "flex flex-wrap items-center justify-between gap-3 rounded-[var(--bt-radius-md)] border px-3.5 py-2.5 text-xs",
        cfg.tone,
        className,
      )}
    >
      <div className="space-y-0.5">
        <p className="font-mono font-semibold uppercase tracking-wide">{cfg.label}</p>
        {detail ? <p className="text-[var(--bt-text-secondary)]">{detail}</p> : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}
