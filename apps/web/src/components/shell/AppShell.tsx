"use client";

import { Avatar, Badge, Button, Divider, IconButton, Tooltip } from "@blocktrace/ui";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useRef, useState, type ReactNode } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import { NavIcon } from "@/components/shell/nav-icons";
import {
  getActiveNavItem,
  getBreadcrumbs,
  isNavItemActive,
  NAV_SECTIONS,
} from "@/lib/navigation";

interface AppShellProps {
  children: ReactNode;
}

export function AppShell({ children }: AppShellProps) {
  const pathname = usePathname() ?? "/dashboard";
  const router = useRouter();
  const { user, signOut } = useAuth();
  const [collapsed, setCollapsed] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);
  const [signingOut, setSigningOut] = useState(false);
  const mobileMenuButtonRef = useRef<HTMLButtonElement>(null);
  const mobileCloseButtonRef = useRef<HTMLButtonElement>(null);
  const prevPathnameRef = useRef(pathname);

  const initials = user
    ? user.display_name
        .split(/\s+/)
        .filter(Boolean)
        .slice(0, 2)
        .map((part) => part[0] ?? "")
        .join("")
        .toUpperCase()
    : "--";

  const handleSignOut = async () => {
    setSigningOut(true);
    try {
      await signOut();
      router.replace("/login");
    } finally {
      setSigningOut(false);
    }
  };

  const activeItem = getActiveNavItem(pathname);
  const breadcrumbs = getBreadcrumbs(pathname);

  // Close mobile drawer when route changes
  useEffect(() => {
    if (prevPathnameRef.current !== pathname) {
      prevPathnameRef.current = pathname;
      setMobileOpen(false);
    }
  }, [pathname]);

  // Escape-key dismissal, focus move into drawer, and body scroll lock
  useEffect(() => {
    if (!mobileOpen) {
      return;
    }
    mobileCloseButtonRef.current?.focus();
    const prevOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";
    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setMobileOpen(false);
        mobileMenuButtonRef.current?.focus();
      }
    };
    window.addEventListener("keydown", handleKeyDown);
    return () => {
      document.body.style.overflow = prevOverflow;
      window.removeEventListener("keydown", handleKeyDown);
    };
  }, [mobileOpen]);

  const closeMobileDrawer = () => {
    setMobileOpen(false);
    mobileMenuButtonRef.current?.focus();
  };

  const renderNavSections = (isCompact: boolean) => (
    <nav
      aria-label="Primary navigation"
      className={[
        "flex-1 space-y-5 px-2.5 py-4",
        isCompact ? "overflow-visible" : "overflow-y-auto",
      ].join(" ")}
    >
      {NAV_SECTIONS.map((section, idx) => (
        <div key={section.id} className="space-y-1">
          {section.id === "administration" && idx > 0 ? (
            <Divider className="mb-4" />
          ) : null}
          {!isCompact ? (
            <p className="px-2.5 pb-1 font-mono text-[10px] font-semibold uppercase tracking-[0.14em] text-[var(--bt-text-muted)]">
              {section.label}
            </p>
          ) : null}
          <ul className="space-y-0.5">
            {section.items.map((item) => {
              const active = isNavItemActive(item, pathname);
              const link = (
                <Link
                  href={item.href}
                  aria-current={active ? "page" : undefined}
                  aria-label={isCompact ? item.label : undefined}
                  className={[
                    "flex items-center rounded-[var(--bt-radius-md)] border text-sm font-medium transition-colors duration-[var(--bt-motion-fast)]",
                    isCompact ? "justify-center px-2 py-2" : "gap-2.5 px-2.5 py-2",
                    active
                      ? "border-[var(--bt-accent-primary)]/35 bg-[var(--bt-accent-primary-muted)] text-[var(--bt-text-primary)]"
                      : "border-transparent text-[var(--bt-text-secondary)] hover:bg-[var(--bt-surface-elevated)] hover:text-[var(--bt-text-primary)]",
                  ].join(" ")}
                >
                  <NavIcon
                    name={item.id}
                    className={
                      active
                        ? "h-4 w-4 shrink-0 text-[var(--bt-accent-primary)]"
                        : "h-4 w-4 shrink-0 text-[var(--bt-text-muted)]"
                    }
                  />
                  {!isCompact ? <span className="truncate">{item.label}</span> : null}
                </Link>
              );

              return (
                <li key={item.id}>
                  {isCompact ? (
                    <Tooltip content={item.label} placement="right" className="w-full justify-center">
                      {link}
                    </Tooltip>
                  ) : (
                    link
                  )}
                </li>
              );
            })}
          </ul>
        </div>
      ))}
    </nav>
  );

  return (
    <div className="flex min-h-screen w-full overflow-x-hidden bg-bt-bg-primary text-bt-text-primary">
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-[var(--bt-z-toast)] focus:rounded-[var(--bt-radius-md)] focus:bg-[var(--bt-accent-primary)] focus:px-3 focus:py-2 focus:text-xs focus:font-semibold focus:text-[var(--bt-text-inverse)]"
      >
        Skip to main content
      </a>
      {/* Persistent Desktop Sidebar */}
      <aside
        aria-label="Workspace sidebar"
        className={[
          "hidden shrink-0 flex-col border-r border-[var(--bt-border-subtle)] bg-[var(--bt-bg-secondary)] transition-[width] duration-[var(--bt-motion-normal)] lg:flex",
          collapsed ? "w-16" : "w-64",
        ].join(" ")}
      >
        <div
          className={[
            "flex h-14 shrink-0 items-center border-b border-[var(--bt-border-subtle)]",
            collapsed ? "justify-center px-2" : "justify-between px-4",
          ].join(" ")}
        >
          <Link
            href="/dashboard"
            className="flex min-w-0 items-center gap-2.5 text-[var(--bt-text-primary)]"
          >
            <span
              aria-hidden="true"
              className="flex h-7 w-7 shrink-0 items-center justify-center rounded-[var(--bt-radius-md)] border border-[var(--bt-accent-primary)]/40 bg-[var(--bt-accent-primary-muted)] font-mono text-xs font-bold text-[var(--bt-accent-primary)]"
            >
              BT
            </span>
            {!collapsed ? (
              <span className="truncate font-mono text-xs font-semibold tracking-[0.12em]">
                BLOCKTRACE AI
              </span>
            ) : null}
          </Link>
          {!collapsed ? (
            <Badge tone="neutral" className="shrink-0 font-mono text-[9px]">
              SIH26183
            </Badge>
          ) : null}
        </div>
        {renderNavSections(collapsed)}
        {!collapsed ? (
          <div className="border-t border-[var(--bt-border-subtle)] px-4 py-3">
            <p className="font-mono text-[10px] uppercase tracking-wider text-[var(--bt-text-muted)]">
              Auth · Cases · Intake
            </p>
            <p className="mt-0.5 text-[11px] text-[var(--bt-text-muted)]">
              Blockchain tracing pending
            </p>
          </div>
        ) : null}
      </aside>

      {/* Mobile Navigation Drawer */}
      {mobileOpen ? (
        <div
          className="fixed inset-0 z-[var(--bt-z-modal)] flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Mobile navigation"
        >
          <div
            className="fixed inset-0 bg-black/70"
            aria-hidden="true"
            onClick={closeMobileDrawer}
          />
          <div className="relative z-10 flex h-full w-72 max-w-[85vw] flex-col border-r border-[var(--bt-border-default)] bg-[var(--bt-bg-secondary)] shadow-[var(--bt-shadow-lg)]">
            <div className="flex h-14 items-center justify-between border-b border-[var(--bt-border-subtle)] px-4">
              <Link
                href="/dashboard"
                className="flex items-center gap-2 font-mono text-xs font-semibold tracking-[0.12em] text-[var(--bt-text-primary)]"
              >
                <span
                  aria-hidden="true"
                  className="flex h-7 w-7 items-center justify-center rounded-[var(--bt-radius-md)] border border-[var(--bt-accent-primary)]/40 bg-[var(--bt-accent-primary-muted)] font-mono text-xs font-bold text-[var(--bt-accent-primary)]"
                >
                  BT
                </span>
                BLOCKTRACE AI
              </Link>
              <button
                ref={mobileCloseButtonRef}
                type="button"
                aria-label="Close navigation"
                title="Close navigation"
                onClick={closeMobileDrawer}
                className="inline-flex h-9 w-9 items-center justify-center rounded-[var(--bt-radius-md)] text-[var(--bt-text-secondary)] hover:bg-[var(--bt-surface-elevated)] hover:text-[var(--bt-text-primary)]"
              >
                <svg
                  viewBox="0 0 24 24"
                  fill="none"
                  stroke="currentColor"
                  strokeWidth={1.75}
                  className="h-4 w-4"
                  aria-hidden="true"
                >
                  <path d="M18 6 6 18" />
                  <path d="m6 6 12 12" />
                </svg>
              </button>
            </div>
            {renderNavSections(false)}
          </div>
        </div>
      ) : null}

      {/* Main Column */}
      <div className="flex min-w-0 flex-1 flex-col">
        <header className="sticky top-0 z-[var(--bt-z-sticky)] flex h-14 shrink-0 items-center justify-between gap-3 border-b border-[var(--bt-border-subtle)] bg-[var(--bt-bg-secondary)]/95 px-4 backdrop-blur sm:px-6">
          <div className="flex min-w-0 items-center gap-3">
            {/* Mobile menu trigger */}
            <button
              ref={mobileMenuButtonRef}
              type="button"
              aria-label="Open navigation"
              aria-expanded={mobileOpen}
              onClick={() => setMobileOpen(true)}
              className="inline-flex h-9 w-9 shrink-0 items-center justify-center rounded-[var(--bt-radius-md)] text-[var(--bt-text-secondary)] hover:bg-[var(--bt-surface-elevated)] hover:text-[var(--bt-text-primary)] lg:hidden"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.75}
                className="h-4 w-4"
                aria-hidden="true"
              >
                <path d="M4 7h16" />
                <path d="M4 12h16" />
                <path d="M4 17h16" />
              </svg>
            </button>

            {/* Desktop collapse toggle */}
            <IconButton
              label={collapsed ? "Expand sidebar" : "Collapse sidebar"}
              aria-pressed={collapsed}
              onClick={() => setCollapsed((prev) => !prev)}
              className="hidden lg:inline-flex"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.75}
                className="h-4 w-4"
                aria-hidden="true"
              >
                <rect x="3" y="4" width="18" height="16" rx="2" />
                <path d="M9 4v16" />
              </svg>
            </IconButton>

            <div className="min-w-0">
              <nav aria-label="Breadcrumb" className="hidden items-center gap-1.5 text-[11px] text-[var(--bt-text-muted)] sm:flex">
                {breadcrumbs.map((crumb, idx) => (
                  <span key={`${crumb.label}-${idx}`} className="inline-flex items-center gap-1.5">
                    {idx > 0 ? <span aria-hidden="true">/</span> : null}
                    {crumb.href ? (
                      <Link
                        href={crumb.href}
                        className="hover:text-[var(--bt-text-primary)]"
                      >
                        {crumb.label}
                      </Link>
                    ) : (
                      <span className="text-[var(--bt-text-secondary)]">{crumb.label}</span>
                    )}
                  </span>
                ))}
              </nav>
              <p className="truncate text-sm font-semibold tracking-tight text-[var(--bt-text-primary)]">
                {activeItem?.label ?? "Workspace"}
              </p>
            </div>
          </div>

          {/* Honest nonfunctional topbar placeholders */}
          <div className="flex shrink-0 items-center gap-2">
            <button
              type="button"
              disabled
              aria-label="Global search (not yet implemented)"
              title="Global search is a placeholder and not yet implemented."
              className="hidden h-8 items-center gap-2 rounded-[var(--bt-radius-md)] border border-[var(--bt-border-default)] bg-[var(--bt-bg-primary)] px-3 text-xs text-[var(--bt-text-muted)] opacity-70 sm:inline-flex"
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.75}
                className="h-3.5 w-3.5"
                aria-hidden="true"
              >
                <circle cx="11" cy="11" r="7" />
                <path d="m20 20-3.5-3.5" />
              </svg>
              <span>Search (placeholder)</span>
            </button>

            <IconButton
              label="Notifications (not yet implemented)"
              disabled
              title="Notifications are a placeholder and not yet implemented."
            >
              <svg
                viewBox="0 0 24 24"
                fill="none"
                stroke="currentColor"
                strokeWidth={1.75}
                className="h-4 w-4"
                aria-hidden="true"
              >
                <path d="M18 8a6 6 0 1 0-12 0c0 7-3 7-3 9h18c0-2-3-2-3-9Z" />
                <path d="M13.7 21a2 2 0 0 1-3.4 0" />
              </svg>
            </IconButton>

            <div className="flex items-center gap-2">
              <Avatar
                initials={initials}
                label={user ? `${user.display_name} (${user.role})` : "Unauthenticated"}
                size="sm"
              />
              {user ? (
                <div className="hidden text-left leading-tight md:block">
                  <p className="max-w-[140px] truncate text-xs font-medium text-[var(--bt-text-primary)]">
                    {user.display_name}
                  </p>
                  <p className="font-mono text-[10px] text-[var(--bt-text-muted)]">{user.role}</p>
                </div>
              ) : null}
              <Button
                variant="ghost"
                size="sm"
                loading={signingOut}
                onClick={() => void handleSignOut()}
              >
                Sign out
              </Button>
            </div>
          </div>
        </header>

        <main id="main-content" className="min-w-0 flex-1">
          {children}
        </main>
      </div>
    </div>
  );
}
