import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  ALL_NAV_ITEMS,
  getActiveNavItem,
  getBreadcrumbs,
  isNavItemActive,
  normalizePath,
} from "./navigation.ts";

const EXPECTED_ROUTES = [
  "/dashboard",
  "/investigations",
  "/investigations/new",
  "/explorer",
  "/fund-flow",
  "/exchange-intelligence",
  "/ai-lab",
  "/intelligence-network",
  "/evidence",
  "/reports",
  "/monitoring",
  "/admin",
];

describe("navigation configuration and matching", () => {
  it("contains all 12 required routes without duplicates", () => {
    const hrefs = ALL_NAV_ITEMS.map((item) => item.href);
    assert.deepEqual(hrefs, EXPECTED_ROUTES);
    assert.equal(new Set(hrefs).size, 12);
  });

  it("normalizes trailing slashes safely", () => {
    assert.equal(normalizePath("/dashboard/"), "/dashboard");
    assert.equal(normalizePath("/investigations/new/"), "/investigations/new");
    assert.equal(normalizePath("/"), "/");
  });

  it("distinguishes /investigations from /investigations/new", () => {
    const investigations = ALL_NAV_ITEMS.find((i) => i.href === "/investigations")!;
    const newInvestigation = ALL_NAV_ITEMS.find((i) => i.href === "/investigations/new")!;

    assert.equal(isNavItemActive(investigations, "/investigations"), true);
    assert.equal(isNavItemActive(newInvestigation, "/investigations"), false);

    assert.equal(isNavItemActive(investigations, "/investigations/new"), false);
    assert.equal(isNavItemActive(newInvestigation, "/investigations/new"), true);

    assert.equal(isNavItemActive(investigations, "/investigations/new/"), false);
    assert.equal(isNavItemActive(newInvestigation, "/investigations/new/"), true);
  });

  it("highlights /investigations for nested case detail routes", () => {
    const investigations = ALL_NAV_ITEMS.find((i) => i.href === "/investigations")!;
    const newInvestigation = ALL_NAV_ITEMS.find((i) => i.href === "/investigations/new")!;

    assert.equal(isNavItemActive(investigations, "/investigations/case-123"), true);
    assert.equal(isNavItemActive(newInvestigation, "/investigations/case-123"), false);
    assert.equal(getActiveNavItem("/investigations/case-123")?.href, "/investigations");
  });

  it("resolves every required route to itself as active", () => {
    for (const route of EXPECTED_ROUTES) {
      assert.equal(getActiveNavItem(route)?.href, route, `Expected ${route} to resolve to itself`);
    }
  });

  it("builds accurate breadcrumbs for flat and nested routes", () => {
    assert.deepEqual(getBreadcrumbs("/dashboard"), [
      { label: "BLOCKTRACE AI", href: "/dashboard" },
      { label: "Command Center" },
    ]);
    assert.deepEqual(getBreadcrumbs("/investigations/new"), [
      { label: "BLOCKTRACE AI", href: "/dashboard" },
      { label: "Investigations", href: "/investigations" },
      { label: "New Investigation" },
    ]);
  });
});
