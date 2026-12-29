export type NavIconKey =
  | "dashboard"
  | "investigations"
  | "new-investigation"
  | "explorer"
  | "fund-flow"
  | "exchange"
  | "ai-lab"
  | "network"
  | "evidence"
  | "reports"
  | "monitoring"
  | "admin";

export interface NavItem {
  id: NavIconKey;
  label: string;
  href: string;
  section: "primary" | "intelligence" | "governance" | "administration";
  description: string;
  matchExact?: boolean;
}

export interface NavSection {
  id: NavItem["section"];
  label: string;
  items: NavItem[];
}

export const NAV_SECTIONS: NavSection[] = [
  {
    id: "primary",
    label: "Workspace",
    items: [
      {
        id: "dashboard",
        label: "Command Center",
        href: "/dashboard",
        section: "primary",
        description: "Central entry point for forensic investigations.",
      },
      {
        id: "investigations",
        label: "Investigations",
        href: "/investigations",
        section: "primary",
        description: "Investigation management and case discovery.",
        matchExact: true,
      },
      {
        id: "new-investigation",
        label: "New Investigation",
        href: "/investigations/new",
        section: "primary",
        description: "Structured intake entry point for a new forensic case.",
      },
    ],
  },
  {
    id: "intelligence",
    label: "Forensic Intelligence",
    items: [
      {
        id: "explorer",
        label: "Blockchain Explorer",
        href: "/explorer",
        section: "intelligence",
        description: "Multi-chain wallet, transaction, and block intelligence.",
      },
      {
        id: "fund-flow",
        label: "Fund Flow Intelligence",
        href: "/fund-flow",
        section: "intelligence",
        description: "Bounded multi-hop fund tracing and transaction-flow analysis.",
      },
      {
        id: "exchange",
        label: "Exchange Intelligence",
        href: "/exchange-intelligence",
        section: "intelligence",
        description: "Evidence-backed exchange attribution and VASP intelligence.",
      },
      {
        id: "ai-lab",
        label: "AI Investigation Lab",
        href: "/ai-lab",
        section: "intelligence",
        description: "Evidence-grounded AI investigation orchestration workspace.",
      },
      {
        id: "network",
        label: "Intelligence Network",
        href: "/intelligence-network",
        section: "intelligence",
        description: "Cross-case relationship and entity overlap graph.",
      },
    ],
  },
  {
    id: "governance",
    label: "Evidence & Reporting",
    items: [
      {
        id: "evidence",
        label: "Evidence Vault",
        href: "/evidence",
        section: "governance",
        description: "Digital evidence preservation, hashing, and integrity verification.",
      },
      {
        id: "reports",
        label: "Reports",
        href: "/reports",
        section: "governance",
        description: "Reproducible, provenance-tagged forensic reporting.",
      },
      {
        id: "monitoring",
        label: "Monitoring",
        href: "/monitoring",
        section: "governance",
        description: "Watchlist monitoring and alert management.",
      },
    ],
  },
  {
    id: "administration",
    label: "System",
    items: [
      {
        id: "admin",
        label: "Administration",
        href: "/admin",
        section: "administration",
        description: "Platform configuration, access management, and governance.",
      },
    ],
  },
];

export const ALL_NAV_ITEMS: NavItem[] = NAV_SECTIONS.flatMap((s) => s.items);

/**
 * Normalize pathname (strip trailing slash except root) for consistent matching.
 */
export function normalizePath(pathname: string): string {
  if (pathname.length > 1 && pathname.endsWith("/")) {
    return pathname.slice(0, -1);
  }
  return pathname;
}

/**
 * Return True when a navigation item should be highlighted as active.
 * Handles nested routes cleanly without letting /investigations highlight /investigations/new.
 */
export function isNavItemActive(item: NavItem, rawPathname: string): boolean {
  const pathname = normalizePath(rawPathname);
  const href = normalizePath(item.href);

  if (pathname === href) {
    return true;
  }
  if (item.matchExact) {
    // Allow nested detail routes like /investigations/case-123,
    // but NOT sibling nav routes like /investigations/new.
    const isSiblingNavRoute = ALL_NAV_ITEMS.some(
      (other) => other.href !== item.href && normalizePath(other.href) === pathname,
    );
    if (isSiblingNavRoute) {
      return false;
    }
    return pathname.startsWith(`${href}/`);
  }
  return pathname.startsWith(`${href}/`);
}

export interface BreadcrumbItem {
  label: string;
  href?: string;
}

export function getActiveNavItem(rawPathname: string): NavItem | undefined {
  return ALL_NAV_ITEMS.find((item) => isNavItemActive(item, rawPathname));
}

export function getBreadcrumbs(rawPathname: string): BreadcrumbItem[] {
  const pathname = normalizePath(rawPathname);
  const active = getActiveNavItem(pathname);
  if (!active) {
    return [{ label: "BLOCKTRACE AI", href: "/dashboard" }];
  }
  if (active.href === "/investigations/new") {
    return [
      { label: "BLOCKTRACE AI", href: "/dashboard" },
      { label: "Investigations", href: "/investigations" },
      { label: "New Investigation" },
    ];
  }
  return [
    { label: "BLOCKTRACE AI", href: "/dashboard" },
    { label: active.label },
  ];
}
