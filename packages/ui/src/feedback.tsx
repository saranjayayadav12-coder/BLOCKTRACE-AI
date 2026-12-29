import type { ReactNode } from "react";
import { cn } from "./lib/cn";
import { Button } from "./primitives";

export type AlertTone = "info" | "success" | "warning" | "critical";

const ALERT_STYLES: Record<AlertTone, string> = {
  info: "border-[var(--bt-status-info)]/35 bg-[var(--bt-status-info-bg)] text-[var(--bt-status-info)]",
  success:
    "border-[var(--bt-status-success)]/35 bg-[var(--bt-status-success-bg)] text-[var(--bt-status-success)]",
  warning:
    "border-[var(--bt-status-warning)]/35 bg-[var(--bt-status-warning-bg)] text-[var(--bt-status-warning)]",
  critical:
    "border-[var(--bt-status-critical)]/35 bg-[var(--bt-status-critical-bg)] text-[var(--bt-status-critical)]",
};

export interface AlertProps {
  tone?: AlertTone;
  title: string;
  description?: string;
  action?: ReactNode;
  className?: string;
}

export function Alert({
  tone = "info",
  title,
  description,
  action,
  className,
}: AlertProps) {
  return (
    <div
      role={tone === "critical" ? "alert" : "status"}
      className={cn(
        "flex flex-wrap items-start justify-between gap-3 rounded-[var(--bt-radius-md)] border px-4 py-3 text-sm",
        ALERT_STYLES[tone],
        className,
      )}
    >
      <div className="min-w-0 space-y-0.5">
        <p className="font-medium text-[var(--bt-text-primary)]">{title}</p>
        {description ? (
          <p className="text-xs leading-relaxed text-[var(--bt-text-secondary)]">{description}</p>
        ) : null}
      </div>
      {action ? <div className="shrink-0">{action}</div> : null}
    </div>
  );
}

export interface ToastProps {
  tone?: AlertTone;
  title: string;
  description?: string;
  onDismiss?: () => void;
  className?: string;
}

export function Toast({
  tone = "info",
  title,
  description,
  onDismiss,
  className,
}: ToastProps) {
  return (
    <div
      role={tone === "critical" ? "alert" : "status"}
      aria-live={tone === "critical" ? "assertive" : "polite"}
      className={cn(
        "flex w-full max-w-sm items-start justify-between gap-3 rounded-[var(--bt-radius-lg)] border bg-[var(--bt-surface-overlay)] px-4 py-3 shadow-[var(--bt-shadow-lg)]",
        ALERT_STYLES[tone],
        className,
      )}
    >
      <div className="min-w-0 space-y-0.5">
        <p className="text-sm font-medium text-[var(--bt-text-primary)]">{title}</p>
        {description ? (
          <p className="text-xs text-[var(--bt-text-secondary)]">{description}</p>
        ) : null}
      </div>
      {onDismiss ? (
        <Button variant="ghost" size="sm" onClick={onDismiss} aria-label="Dismiss notification">
          Close
        </Button>
      ) : null}
    </div>
  );
}

export interface LoadingIndicatorProps {
  label?: string;
  size?: "sm" | "md";
  className?: string;
}

export function LoadingIndicator({
  label = "Loading",
  size = "md",
  className,
}: LoadingIndicatorProps) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={cn("inline-flex items-center gap-2 text-sm text-[var(--bt-text-secondary)]", className)}
    >
      <span
        aria-hidden="true"
        className={cn(
          "animate-spin rounded-full border-2 border-[var(--bt-border-strong)] border-t-[var(--bt-accent-primary)]",
          size === "sm" ? "h-3.5 w-3.5" : "h-4 w-4",
        )}
      />
      <span>{label}</span>
    </div>
  );
}

export interface SkeletonProps {
  className?: string;
}

export function Skeleton({ className }: SkeletonProps) {
  return (
    <div
      aria-hidden="true"
      className={cn(
        "animate-pulse rounded-[var(--bt-radius-md)] bg-[var(--bt-surface-overlay)]",
        className,
      )}
    />
  );
}

export interface EmptyStateProps {
  title: string;
  description: string;
  action?: ReactNode;
  className?: string;
}

export function EmptyState({ title, description, action, className }: EmptyStateProps) {
  return (
    <div
      className={cn(
        "flex flex-col items-center justify-center gap-3 rounded-[var(--bt-radius-lg)] border border-dashed border-[var(--bt-border-default)] bg-[var(--bt-bg-secondary)] px-6 py-10 text-center",
        className,
      )}
    >
      <p className="text-sm font-semibold text-[var(--bt-text-primary)]">{title}</p>
      <p className="max-w-md text-xs leading-relaxed text-[var(--bt-text-muted)]">{description}</p>
      {action ? <div className="pt-1">{action}</div> : null}
    </div>
  );
}

export interface ErrorStateProps {
  title: string;
  description: string;
  code?: string;
  onRetry?: () => void;
  className?: string;
}

export function ErrorState({ title, description, code, onRetry, className }: ErrorStateProps) {
  return (
    <div
      role="alert"
      className={cn(
        "flex flex-col items-start gap-3 rounded-[var(--bt-radius-lg)] border border-[var(--bt-status-critical)]/35 bg-[var(--bt-status-critical-bg)] px-5 py-4",
        className,
      )}
    >
      <div className="space-y-1">
        <p className="text-sm font-semibold text-[var(--bt-text-primary)]">{title}</p>
        <p className="text-xs leading-relaxed text-[var(--bt-text-secondary)]">{description}</p>
        {code ? (
          <p className="font-mono text-[11px] text-[var(--bt-status-critical)]">Code: {code}</p>
        ) : null}
      </div>
      {onRetry ? (
        <Button variant="secondary" size="sm" onClick={onRetry}>
          Retry
        </Button>
      ) : null}
    </div>
  );
}

export interface TooltipProps {
  content: string;
  placement?: "top" | "right";
  children: ReactNode;
  className?: string;
}

/** Accessible CSS-only tooltip using focus-within and hover. */
export function Tooltip({ content, placement = "top", children, className }: TooltipProps) {
  const positionClass =
    placement === "right"
      ? "left-full top-1/2 ml-2.5 -translate-y-1/2"
      : "bottom-full left-1/2 mb-2 -translate-x-1/2";
  return (
    <span className={cn("group relative inline-flex", className)}>
      {children}
      <span
        role="tooltip"
        className={cn(
          "pointer-events-none absolute z-[var(--bt-z-tooltip)] whitespace-nowrap rounded-[var(--bt-radius-md)] border border-[var(--bt-border-strong)] bg-[var(--bt-surface-overlay)] px-2.5 py-1 text-[11px] text-[var(--bt-text-primary)] opacity-0 shadow-[var(--bt-shadow-md)] transition-opacity duration-[var(--bt-motion-fast)] group-hover:opacity-100 group-focus-within:opacity-100",
          positionClass,
        )}
      >
        {content}
      </span>
    </span>
  );
}

export interface ConfirmDialogProps {
  open: boolean;
  title: string;
  description: string;
  confirmLabel?: string;
  cancelLabel?: string;
  destructive?: boolean;
  onConfirm: () => void;
  onCancel: () => void;
}

export function ConfirmDialog({
  open,
  title,
  description,
  confirmLabel = "Confirm",
  cancelLabel = "Cancel",
  destructive = false,
  onConfirm,
  onCancel,
}: ConfirmDialogProps) {
  if (!open) {
    return null;
  }
  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="bt-confirm-dialog-title"
      className="fixed inset-0 z-[var(--bt-z-modal)] flex items-center justify-center bg-black/70 p-4"
    >
      <div className="w-full max-w-md rounded-[var(--bt-radius-xl)] border border-[var(--bt-border-strong)] bg-[var(--bt-surface-overlay)] p-6 shadow-[var(--bt-shadow-lg)]">
        <h2
          id="bt-confirm-dialog-title"
          className="text-base font-semibold text-[var(--bt-text-primary)]"
        >
          {title}
        </h2>
        <p className="mt-2 text-sm leading-relaxed text-[var(--bt-text-secondary)]">
          {description}
        </p>
        <div className="mt-5 flex justify-end gap-2">
          <Button variant="ghost" onClick={onCancel}>
            {cancelLabel}
          </Button>
          <Button variant={destructive ? "danger" : "primary"} onClick={onConfirm}>
            {confirmLabel}
          </Button>
        </div>
      </div>
    </div>
  );
}
