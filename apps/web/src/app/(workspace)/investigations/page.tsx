"use client";

import type {
  InvestigationListResponse,
  InvestigationPriority,
  InvestigationSeverity,
  InvestigationStatus,
} from "@blocktrace/shared-types";
import {
  Badge,
  Button,
  DataTable,
  DataTableBody,
  DataTableCell,
  DataTableHead,
  DataTableHeaderCell,
  DataTableRow,
  EmptyState,
  ErrorState,
  Input,
  LoadingIndicator,
  MonoValue,
  PageContainer,
  ProvenanceBadge,
  SectionHeader,
  Select,
  TimestampDisplay,
  Toolbar,
} from "@blocktrace/ui";
import Link from "next/link";
import { useCallback, useEffect, useState } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import { ApiRequestError, listInvestigations } from "@/lib/api-client";
import { hasClientPermission } from "@/lib/auth-helpers";
import {
  formatLossAmount,
  SEVERITY_BADGE_TONE,
  STATUS_BADGE_TONE,
  STATUS_LABELS,
} from "@/lib/investigation-helpers";

export default function InvestigationsPage() {
  const { permissions } = useAuth();
  const canCreate = hasClientPermission(permissions, "investigations:write");

  const [data, setData] = useState<InvestigationListResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [searchInput, setSearchInput] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState<InvestigationStatus | "">("");
  const [severityFilter, setSeverityFilter] = useState<InvestigationSeverity | "">("");
  const [priorityFilter, setPriorityFilter] = useState<InvestigationPriority | "">("");
  const [sortBy, setSortBy] = useState("created_at");
  const [sortDir, setSortDir] = useState<"asc" | "desc">("desc");
  const [page, setPage] = useState(1);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await listInvestigations({
        page,
        pageSize: 20,
        search,
        status: statusFilter,
        severity: severityFilter,
        priority: priorityFilter,
        sortBy,
        sortDir,
      });
      setData(response);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setError(err.message);
      } else {
        setError("Unable to load investigations.");
      }
    } finally {
      setLoading(false);
    }
  }, [page, search, statusFilter, severityFilter, priorityFilter, sortBy, sortDir]);

  useEffect(() => {
    void load();
  }, [load]);

  const applySearch = (event: React.FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    setPage(1);
    setSearch(searchInput.trim());
  };

  return (
    <PageContainer className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="neutral">Case Management</Badge>
        <ProvenanceBadge status={error ? "UNAVAILABLE" : "VERIFIED"} />
      </div>

      <SectionHeader
        title="Investigations"
        description="Search, filter, and manage persisted financial-crime investigations."
        actions={
          canCreate ? (
            <Link
              href="/investigations/new"
              className="inline-flex h-9 items-center justify-center rounded-[var(--bt-radius-md)] bg-[var(--bt-accent-primary)] px-4 text-sm font-medium text-[var(--bt-text-inverse)] transition-colors hover:bg-[var(--bt-accent-primary-hover)]"
            >
              New Investigation
            </Link>
          ) : null
        }
      />

      <Toolbar className="gap-3">
        <form onSubmit={applySearch} className="flex min-w-[220px] flex-1 items-center gap-2">
          <Input
            aria-label="Search by reference ID or title"
            placeholder="Search reference ID or title…"
            value={searchInput}
            onChange={(e) => setSearchInput(e.target.value)}
          />
          <Button type="submit" variant="secondary" size="sm">
            Search
          </Button>
        </form>

        <div className="flex flex-wrap items-center gap-2">
          <Select
            aria-label="Filter by status"
            value={statusFilter}
            onChange={(e) => {
              setPage(1);
              setStatusFilter(e.target.value as InvestigationStatus | "");
            }}
            className="w-40"
          >
            <option value="">All statuses</option>
            <option value="DRAFT">Draft</option>
            <option value="OPEN">Open</option>
            <option value="UNDER_INVESTIGATION">Under Investigation</option>
            <option value="ON_HOLD">On Hold</option>
            <option value="CLOSED">Closed</option>
          </Select>

          <Select
            aria-label="Filter by severity"
            value={severityFilter}
            onChange={(e) => {
              setPage(1);
              setSeverityFilter(e.target.value as InvestigationSeverity | "");
            }}
            className="w-36"
          >
            <option value="">All severities</option>
            <option value="CRITICAL">Critical</option>
            <option value="HIGH">High</option>
            <option value="MEDIUM">Medium</option>
            <option value="LOW">Low</option>
          </Select>

          <Select
            aria-label="Filter by priority"
            value={priorityFilter}
            onChange={(e) => {
              setPage(1);
              setPriorityFilter(e.target.value as InvestigationPriority | "");
            }}
            className="w-32"
          >
            <option value="">All priorities</option>
            <option value="P1">P1</option>
            <option value="P2">P2</option>
            <option value="P3">P3</option>
            <option value="P4">P4</option>
          </Select>

          <Select
            aria-label="Sort investigations"
            value={`${sortBy}:${sortDir}`}
            onChange={(e) => {
              const [col, dir] = e.target.value.split(":");
              setPage(1);
              setSortBy(col ?? "created_at");
              setSortDir(dir === "asc" ? "asc" : "desc");
            }}
            className="w-44"
          >
            <option value="created_at:desc">Newest first</option>
            <option value="created_at:asc">Oldest first</option>
            <option value="updated_at:desc">Recently updated</option>
            <option value="severity:desc">Severity</option>
            <option value="priority:asc">Priority (P1 first)</option>
          </Select>
        </div>
      </Toolbar>

      {loading ? (
        <div className="flex justify-center py-12">
          <LoadingIndicator label="Loading investigations…" />
        </div>
      ) : error ? (
        <ErrorState
          title="Unable to load investigations"
          description={error}
          onRetry={() => void load()}
        />
      ) : !data || data.items.length === 0 ? (
        <EmptyState
          title="No investigations found"
          description={
            search || statusFilter || severityFilter || priorityFilter
              ? "No persisted investigations match the current filters."
              : "No investigations have been created yet."
          }
          action={
            canCreate && !search && !statusFilter && !severityFilter && !priorityFilter ? (
              <Link
                href="/investigations/new"
                className="inline-flex h-9 items-center justify-center rounded-[var(--bt-radius-md)] bg-[var(--bt-accent-primary)] px-4 text-sm font-medium text-[var(--bt-text-inverse)]"
              >
                Create First Investigation
              </Link>
            ) : null
          }
        />
      ) : (
        <div className="space-y-4">
          <DataTable caption="Investigations list">
            <DataTableHead>
              <tr>
                <DataTableHeaderCell>Reference</DataTableHeaderCell>
                <DataTableHeaderCell>Title</DataTableHeaderCell>
                <DataTableHeaderCell>Status</DataTableHeaderCell>
                <DataTableHeaderCell>Severity</DataTableHeaderCell>
                <DataTableHeaderCell>Priority</DataTableHeaderCell>
                <DataTableHeaderCell>Assignee</DataTableHeaderCell>
                <DataTableHeaderCell>Reported Loss</DataTableHeaderCell>
                <DataTableHeaderCell>Updated</DataTableHeaderCell>
              </tr>
            </DataTableHead>
            <DataTableBody>
              {data.items.map((item) => (
                <DataTableRow key={item.id}>
                  <DataTableCell>
                    <Link
                      href={`/investigations/${item.id}`}
                      className="font-mono text-xs font-medium text-[var(--bt-accent-primary)] hover:underline"
                    >
                      {item.reference_id}
                    </Link>
                  </DataTableCell>
                  <DataTableCell className="max-w-[260px]">
                    <Link
                      href={`/investigations/${item.id}`}
                      className="block truncate font-medium text-[var(--bt-text-primary)] hover:text-[var(--bt-accent-primary)]"
                    >
                      {item.title}
                    </Link>
                    <p className="truncate text-[11px] text-[var(--bt-text-muted)]">
                      {item.category}
                    </p>
                  </DataTableCell>
                  <DataTableCell>
                    <Badge tone={STATUS_BADGE_TONE[item.status]}>
                      {STATUS_LABELS[item.status]}
                    </Badge>
                  </DataTableCell>
                  <DataTableCell>
                    <Badge tone={SEVERITY_BADGE_TONE[item.severity]}>{item.severity}</Badge>
                  </DataTableCell>
                  <DataTableCell>
                    <MonoValue value={item.priority} />
                  </DataTableCell>
                  <DataTableCell className="whitespace-nowrap text-xs">
                    {item.assigned_to ? item.assigned_to.display_name : "Unassigned"}
                  </DataTableCell>
                  <DataTableCell className="whitespace-nowrap">
                    <MonoValue
                      value={formatLossAmount(
                        item.reported_loss_amount,
                        item.reported_loss_currency,
                      )}
                      placeholder="Not reported"
                    />
                  </DataTableCell>
                  <DataTableCell className="whitespace-nowrap">
                    <TimestampDisplay isoTimestamp={item.updated_at} />
                  </DataTableCell>
                </DataTableRow>
              ))}
            </DataTableBody>
          </DataTable>

          <div className="flex flex-wrap items-center justify-between gap-3 text-xs text-[var(--bt-text-muted)]">
            <span>
              Showing {data.items.length} of {data.total} investigations (page {data.page} of{" "}
              {Math.max(data.total_pages, 1)})
            </span>
            <div className="flex items-center gap-2">
              <Button
                variant="secondary"
                size="sm"
                disabled={page <= 1}
                onClick={() => setPage((p) => Math.max(1, p - 1))}
              >
                Previous
              </Button>
              <Button
                variant="secondary"
                size="sm"
                disabled={page >= data.total_pages}
                onClick={() => setPage((p) => p + 1)}
              >
                Next
              </Button>
            </div>
          </div>
        </div>
      )}
    </PageContainer>
  );
}
