import type { ReactNode } from "react";
import { cn } from "./lib/cn";

export interface DataTableProps {
  caption?: string;
  children: ReactNode;
  className?: string;
}

export function DataTable({ caption, children, className }: DataTableProps) {
  return (
    <div
      className={cn(
        "w-full overflow-x-auto rounded-[var(--bt-radius-lg)] border border-[var(--bt-border-default)] bg-[var(--bt-bg-secondary)]",
        className,
      )}
    >
      <table className="w-full border-collapse text-left text-sm">
        {caption ? <caption className="sr-only">{caption}</caption> : null}
        {children}
      </table>
    </div>
  );
}

export function DataTableHead({ children }: { children: ReactNode }) {
  return (
    <thead className="border-b border-[var(--bt-border-default)] bg-[var(--bt-surface-muted)]">
      {children}
    </thead>
  );
}

export function DataTableBody({ children }: { children: ReactNode }) {
  return <tbody className="divide-y divide-[var(--bt-border-subtle)]">{children}</tbody>;
}

export function DataTableRow({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <tr
      className={cn(
        "transition-colors duration-[var(--bt-motion-fast)] hover:bg-[var(--bt-surface-elevated)]/70",
        className,
      )}
    >
      {children}
    </tr>
  );
}

export function DataTableHeaderCell({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return (
    <th
      scope="col"
      className={cn(
        "whitespace-nowrap px-4 py-2.5 text-[11px] font-semibold uppercase tracking-wider text-[var(--bt-text-muted)]",
        className,
      )}
    >
      {children}
    </th>
  );
}

export function DataTableCell({
  children,
  className,
}: {
  children: ReactNode;
  className?: string;
}) {
  return <td className={cn("px-4 py-3 text-[var(--bt-text-secondary)]", className)}>{children}</td>;
}

export type IndicatorState = "online" | "degraded" | "offline" | "idle";

const INDICATOR_DOT: Record<IndicatorState, string> = {
  online: "bg-[var(--bt-provenance-live)]",
  degraded: "bg-[var(--bt-status-warning)]",
  offline: "bg-[var(--bt-status-critical)]",
  idle: "bg-[var(--bt-provenance-unavailable)]",
};

export interface StatusIndicatorProps {
  state: IndicatorState;
  label: string;
  className?: string;
}

export function StatusIndicator({ state, label, className }: StatusIndicatorProps) {
  return (
    <span className={cn("inline-flex items-center gap-2 text-xs font-medium", className)}>
      <span
        aria-hidden="true"
        className={cn("h-2 w-2 shrink-0 rounded-full", INDICATOR_DOT[state])}
      />
      <span className="text-[var(--bt-text-secondary)]">{label}</span>
    </span>
  );
}

export interface MetricDisplayProps {
  label: string;
  /** Pass null/undefined when unavailable — renders "Unavailable", never "0". */
  value: string | number | null | undefined;
  supportingText?: string;
  badge?: ReactNode;
  className?: string;
}

export function MetricDisplay({
  label,
  value,
  supportingText,
  badge,
  className,
}: MetricDisplayProps) {
  const isUnavailable = value === null || value === undefined;
  return (
    <div
      className={cn(
        "rounded-[var(--bt-radius-lg)] border border-[var(--bt-border-default)] bg-[var(--bt-surface-elevated)] p-4",
        className,
      )}
    >
      <div className="flex items-center justify-between gap-2">
        <p className="text-xs font-medium text-[var(--bt-text-muted)]">{label}</p>
        {badge}
      </div>
      <p
        className={cn(
          "mt-2 font-mono text-2xl font-semibold tracking-tight",
          isUnavailable
            ? "text-base font-medium text-[var(--bt-provenance-unavailable)]"
            : "text-[var(--bt-text-primary)]",
        )}
      >
        {isUnavailable ? "Unavailable" : value}
      </p>
      {supportingText ? (
        <p className="mt-1 text-xs text-[var(--bt-text-muted)]">{supportingText}</p>
      ) : null}
    </div>
  );
}

export interface MonoValueProps {
  value: string | null | undefined;
  placeholder?: string;
  truncate?: boolean;
  className?: string;
}

export function MonoValue({
  value,
  placeholder = "Unavailable",
  truncate = false,
  className,
}: MonoValueProps) {
  if (!value) {
    return (
      <span className={cn("font-mono text-xs text-[var(--bt-provenance-unavailable)]", className)}>
        {placeholder}
      </span>
    );
  }
  return (
    <code
      title={truncate ? value : undefined}
      className={cn(
        "font-mono text-[13px] text-[var(--bt-text-primary)]",
        truncate && "inline-block max-w-[180px] truncate align-bottom",
        className,
      )}
    >
      {value}
    </code>
  );
}
