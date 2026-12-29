import type { ReactNode } from "react";
import { cn } from "./lib/cn";

export interface CardProps {
  children: ReactNode;
  className?: string;
}

export function Card({ children, className }: CardProps) {
  return (
    <div
      className={cn(
        "rounded-[var(--bt-radius-lg)] border border-[var(--bt-border-default)] bg-[var(--bt-surface-elevated)] p-5 shadow-[var(--bt-shadow-sm)]",
        className,
      )}
    >
      {children}
    </div>
  );
}

export interface PanelProps {
  title?: string;
  description?: string;
  actions?: ReactNode;
  children: ReactNode;
  className?: string;
}

export function Panel({ title, description, actions, children, className }: PanelProps) {
  return (
    <section
      className={cn(
        "rounded-[var(--bt-radius-lg)] border border-[var(--bt-border-default)] bg-[var(--bt-bg-secondary)]",
        className,
      )}
    >
      {title || description || actions ? (
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[var(--bt-border-subtle)] px-5 py-3.5">
          <div className="min-w-0">
            {title ? (
              <h3 className="text-sm font-semibold tracking-tight text-[var(--bt-text-primary)]">
                {title}
              </h3>
            ) : null}
            {description ? (
              <p className="mt-0.5 text-xs text-[var(--bt-text-muted)]">{description}</p>
            ) : null}
          </div>
          {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
        </header>
      ) : null}
      <div className="p-5">{children}</div>
    </section>
  );
}

export interface SectionHeaderProps {
  eyebrow?: string;
  title: string;
  description?: string;
  actions?: ReactNode;
  className?: string;
}

export function SectionHeader({
  eyebrow,
  title,
  description,
  actions,
  className,
}: SectionHeaderProps) {
  return (
    <div className={cn("flex flex-wrap items-end justify-between gap-4", className)}>
      <div className="max-w-3xl space-y-1">
        {eyebrow ? (
          <p className="font-mono text-[11px] font-medium uppercase tracking-[0.14em] text-[var(--bt-accent-primary)]">
            {eyebrow}
          </p>
        ) : null}
        <h2 className="text-lg font-semibold tracking-tight text-[var(--bt-text-primary)] sm:text-xl">
          {title}
        </h2>
        {description ? (
          <p className="text-sm leading-relaxed text-[var(--bt-text-secondary)]">{description}</p>
        ) : null}
      </div>
      {actions ? <div className="flex items-center gap-2">{actions}</div> : null}
    </div>
  );
}

export interface PageContainerProps {
  children: ReactNode;
  className?: string;
}

export function PageContainer({ children, className }: PageContainerProps) {
  return (
    <div className={cn("mx-auto w-full max-w-7xl px-4 py-8 sm:px-6 lg:px-8", className)}>
      {children}
    </div>
  );
}

export interface ResponsiveGridProps {
  columns?: 2 | 3 | 4;
  children: ReactNode;
  className?: string;
}

const GRID_COLUMNS = {
  2: "grid-cols-1 md:grid-cols-2",
  3: "grid-cols-1 md:grid-cols-2 xl:grid-cols-3",
  4: "grid-cols-1 sm:grid-cols-2 xl:grid-cols-4",
};

export function ResponsiveGrid({ columns = 3, children, className }: ResponsiveGridProps) {
  return <div className={cn("grid gap-4", GRID_COLUMNS[columns], className)}>{children}</div>;
}

export interface SidebarPrimitiveProps {
  label: string;
  children: ReactNode;
  className?: string;
}

export function SidebarPrimitive({ label, children, className }: SidebarPrimitiveProps) {
  return (
    <aside
      aria-label={label}
      className={cn(
        "flex w-full flex-col gap-1 border-b border-[var(--bt-border-subtle)] bg-[var(--bt-bg-secondary)] p-3 lg:w-64 lg:border-b-0 lg:border-r",
        className,
      )}
    >
      {children}
    </aside>
  );
}

export interface ToolbarProps {
  children: ReactNode;
  className?: string;
}

export function Toolbar({ children, className }: ToolbarProps) {
  return (
    <div
      role="toolbar"
      className={cn(
        "flex flex-wrap items-center justify-between gap-3 rounded-[var(--bt-radius-md)] border border-[var(--bt-border-subtle)] bg-[var(--bt-bg-secondary)] px-3 py-2",
        className,
      )}
    >
      {children}
    </div>
  );
}
