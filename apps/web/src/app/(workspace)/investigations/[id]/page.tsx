"use client";

import type {
  InvestigationAuditEvent,
  InvestigationDetail,
  InvestigationPriority,
  InvestigationSeverity,
  UserSummary,
} from "@blocktrace/shared-types";
import {
  Alert,
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Input,
  LoadingIndicator,
  MetricDisplay,
  MonoValue,
  PageContainer,
  Panel,
  ProvenanceBadge,
  ResponsiveGrid,
  SectionHeader,
  Select,
  Textarea,
  TimestampDisplay,
} from "@blocktrace/ui";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import {
  ApiRequestError,
  assignInvestigation,
  changeInvestigationStatus,
  closeInvestigation,
  fetchAssignableUsers,
  fetchInvestigation,
  fetchInvestigationAudit,
  reopenInvestigation,
  updateInvestigation,
} from "@/lib/api-client";
import { hasClientPermission } from "@/lib/auth-helpers";
import {
  formatLossAmount,
  SEVERITY_BADGE_TONE,
  STATUS_BADGE_TONE,
  STATUS_LABELS,
} from "@/lib/investigation-helpers";

export default function InvestigationDetailPage() {
  const params = useParams<{ id: string }>();
  const id = params?.id ?? "";
  const { permissions } = useAuth();

  const canWrite = hasClientPermission(permissions, "investigations:write");
  const canAssign = hasClientPermission(permissions, "investigations:assign");
  const canClose = hasClientPermission(permissions, "investigations:close");
  const canReopen = hasClientPermission(permissions, "investigations:reopen");

  const [detail, setDetail] = useState<InvestigationDetail | null>(null);
  const [audit, setAudit] = useState<InvestigationAuditEvent[]>([]);
  const [assignableUsers, setAssignableUsers] = useState<UserSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [actionMessage, setActionMessage] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const [editing, setEditing] = useState(false);
  const [editTitle, setEditTitle] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [editSeverity, setEditSeverity] = useState<InvestigationSeverity>("MEDIUM");
  const [editPriority, setEditPriority] = useState<InvestigationPriority>("P3");

  const [closureReason, setClosureReason] = useState("");
  const [selectedAssignee, setSelectedAssignee] = useState("");

  const load = useCallback(async () => {
    if (!id) return;
    setLoading(true);
    setError(null);
    try {
      const [inv, events] = await Promise.all([
        fetchInvestigation(id),
        fetchInvestigationAudit(id),
      ]);
      setDetail(inv);
      setAudit(events);
      setEditTitle(inv.title);
      setEditDescription(inv.description);
      setEditSeverity(inv.severity);
      setEditPriority(inv.priority);
      setSelectedAssignee(inv.assigned_to?.id ?? "");
      if (canAssign) {
        const users = await fetchAssignableUsers();
        setAssignableUsers(users);
      }
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setError(err.message);
      } else {
        setError("Unable to load investigation.");
      }
    } finally {
      setLoading(false);
    }
  }, [id, canAssign]);

  useEffect(() => {
    void load();
  }, [load]);

  const runAction = async (fn: () => Promise<InvestigationDetail>, successText: string) => {
    setBusy(true);
    setActionError(null);
    setActionMessage(null);
    try {
      const updated = await fn();
      setDetail(updated);
      setEditTitle(updated.title);
      setEditDescription(updated.description);
      setEditSeverity(updated.severity);
      setEditPriority(updated.priority);
      setSelectedAssignee(updated.assigned_to?.id ?? "");
      const events = await fetchInvestigationAudit(id);
      setAudit(events);
      setActionMessage(successText);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setActionError(
          err.status === 409
            ? `${err.message} Click Refresh to load the latest record.`
            : err.message,
        );
      } else {
        setActionError("Action failed.");
      }
    } finally {
      setBusy(false);
    }
  };

  const handleSaveEdit = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!detail) return;
    await runAction(
      () =>
        updateInvestigation(detail.id, {
          version: detail.version,
          title: editTitle.trim(),
          description: editDescription.trim(),
          severity: editSeverity,
          priority: editPriority,
        }),
      "Investigation updated.",
    );
    setEditing(false);
  };

  if (loading) {
    return (
      <PageContainer className="flex min-h-[50vh] items-center justify-center">
        <LoadingIndicator label="Loading investigation record…" />
      </PageContainer>
    );
  }

  if (error || !detail) {
    return (
      <PageContainer className="space-y-4">
        <ErrorState
          title="Unable to load investigation"
          description={error ?? "Investigation record not found."}
          onRetry={() => void load()}
        />
        <Link
          href="/investigations"
          className="inline-flex text-xs font-medium text-[var(--bt-accent-primary)] hover:underline"
        >
          Return to Investigations
        </Link>
      </PageContainer>
    );
  }

  const isClosed = detail.status === "CLOSED";
  const nonCloseTransitions = detail.allowed_next_statuses.filter((s) => s !== "CLOSED");

  return (
    <PageContainer className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <MonoValue value={detail.reference_id} className="font-semibold text-[var(--bt-accent-primary)]" />
        <Badge tone={STATUS_BADGE_TONE[detail.status]}>{STATUS_LABELS[detail.status]}</Badge>
        <Badge tone={SEVERITY_BADGE_TONE[detail.severity]}>{detail.severity}</Badge>
        <Badge tone="neutral">{detail.priority}</Badge>
        <ProvenanceBadge status="VERIFIED" />
      </div>

      <SectionHeader
        title={detail.title}
        description={`${detail.category}${detail.fraud_typology ? ` · ${detail.fraud_typology}` : ""}`}
        actions={
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="ghost"
              size="sm"
              disabled={busy}
              onClick={() => void load()}
            >
              Refresh
            </Button>
            {canWrite && !isClosed ? (
              <Button variant="secondary" size="sm" onClick={() => setEditing((v) => !v)}>
                {editing ? "Cancel Edit" : "Edit Metadata"}
              </Button>
            ) : null}
            <Link
              href={`/investigations/${detail.id}/intake`}
              className="inline-flex h-8 items-center justify-center rounded-[var(--bt-radius-md)] bg-[var(--bt-accent-primary)] px-3 text-xs font-medium text-[var(--bt-text-inverse)] hover:bg-[var(--bt-accent-primary-hover)]"
            >
              Victim Intake
            </Link>
            <Link
              href="/investigations"
              className="inline-flex h-8 items-center justify-center rounded-[var(--bt-radius-md)] border border-[var(--bt-border-default)] px-3 text-xs font-medium text-[var(--bt-text-secondary)] hover:bg-[var(--bt-surface-elevated)]"
            >
              All Investigations
            </Link>
          </div>
        }
      />

      {actionMessage ? <Alert tone="success" title={actionMessage} /> : null}
      {actionError ? <Alert tone="critical" title="Action failed" description={actionError} /> : null}

      <ResponsiveGrid columns={4}>
        <MetricDisplay
          label="Evidence Records"
          value={detail.evidence_summary.evidence_count}
          supportingText="Evidence vault not connected"
          badge={<ProvenanceBadge status="UNAVAILABLE" />}
        />
        <MetricDisplay
          label="Suspect Wallets"
          value={detail.evidence_summary.wallet_count}
          supportingText="No wallets associated yet"
          badge={<ProvenanceBadge status="UNAVAILABLE" />}
        />
        <MetricDisplay
          label="Transactions Analyzed"
          value={detail.evidence_summary.transaction_count}
          supportingText="No blockchain tracing performed"
          badge={<ProvenanceBadge status="UNAVAILABLE" />}
        />
        <MetricDisplay
          label="Reported Loss"
          value={formatLossAmount(detail.reported_loss_amount, detail.reported_loss_currency)}
          supportingText="Victim-reported context"
        />
      </ResponsiveGrid>

      {editing ? (
        <Panel title="Edit Investigation Metadata" description={`Current version: v${detail.version}`}>
          <form onSubmit={(e) => void handleSaveEdit(e)} className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="edit-title" className="text-xs font-medium text-bt-text-secondary">
                Title
              </label>
              <Input
                id="edit-title"
                value={editTitle}
                onChange={(e) => setEditTitle(e.target.value)}
                required
              />
            </div>
            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="edit-desc" className="text-xs font-medium text-bt-text-secondary">
                Description
              </label>
              <Textarea
                id="edit-desc"
                value={editDescription}
                onChange={(e) => setEditDescription(e.target.value)}
                required
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="edit-sev" className="text-xs font-medium text-bt-text-secondary">
                Severity
              </label>
              <Select
                id="edit-sev"
                value={editSeverity}
                onChange={(e) => setEditSeverity(e.target.value as InvestigationSeverity)}
              >
                <option value="LOW">Low</option>
                <option value="MEDIUM">Medium</option>
                <option value="HIGH">High</option>
                <option value="CRITICAL">Critical</option>
              </Select>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="edit-pri" className="text-xs font-medium text-bt-text-secondary">
                Priority
              </label>
              <Select
                id="edit-pri"
                value={editPriority}
                onChange={(e) => setEditPriority(e.target.value as InvestigationPriority)}
              >
                <option value="P1">P1</option>
                <option value="P2">P2</option>
                <option value="P3">P3</option>
                <option value="P4">P4</option>
              </Select>
            </div>
            <div className="flex justify-end gap-2 sm:col-span-2">
              <Button type="submit" variant="primary" loading={busy}>
                Save Changes
              </Button>
            </div>
          </form>
        </Panel>
      ) : null}

      <ResponsiveGrid columns={2}>
        <Panel title="Case Summary & Incident Context">
          <div className="space-y-4 text-xs text-[var(--bt-text-secondary)]">
            <p className="whitespace-pre-wrap leading-relaxed text-[var(--bt-text-primary)]">
              {detail.description}
            </p>
            <dl className="grid grid-cols-2 gap-3 border-t border-[var(--bt-border-subtle)] pt-3">
              <div>
                <dt className="text-[var(--bt-text-muted)]">Victim Reference</dt>
                <dd className="mt-0.5 font-mono text-[var(--bt-text-primary)]">
                  {detail.victim_reference ?? "Not provided"}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--bt-text-muted)]">Reporting Channel</dt>
                <dd className="mt-0.5 text-[var(--bt-text-primary)]">
                  {detail.reporting_channel ?? "Not provided"}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--bt-text-muted)]">Created By</dt>
                <dd className="mt-0.5 text-[var(--bt-text-primary)]">
                  {detail.created_by.display_name} ({detail.created_by.role})
                </dd>
              </div>
              <div>
                <dt className="text-[var(--bt-text-muted)]">Assigned To</dt>
                <dd className="mt-0.5 text-[var(--bt-text-primary)]">
                  {detail.assigned_to ? detail.assigned_to.display_name : "Unassigned"}
                </dd>
              </div>
              <div>
                <dt className="text-[var(--bt-text-muted)]">Created At</dt>
                <dd className="mt-0.5">
                  <TimestampDisplay isoTimestamp={detail.created_at} />
                </dd>
              </div>
              <div>
                <dt className="text-[var(--bt-text-muted)]">Last Updated</dt>
                <dd className="mt-0.5">
                  <TimestampDisplay isoTimestamp={detail.updated_at} />
                </dd>
              </div>
            </dl>
            {detail.closure_reason ? (
              <Alert
                tone="info"
                title="Closure Reason"
                description={detail.closure_reason}
              />
            ) : null}
          </div>
        </Panel>

        <Panel title="Lifecycle & Assignment Controls">
          <div className="space-y-4">
            {canWrite && nonCloseTransitions.length > 0 ? (
              <div className="space-y-2">
                <p className="text-xs font-medium text-bt-text-secondary">
                  Transition Status
                </p>
                <div className="flex flex-wrap gap-2">
                  {nonCloseTransitions.map((next) => (
                    <Button
                      key={next}
                      variant="secondary"
                      size="sm"
                      loading={busy}
                      onClick={() =>
                        void runAction(
                          () => changeInvestigationStatus(detail.id, next, detail.version),
                          `Status changed to ${STATUS_LABELS[next]}.`,
                        )
                      }
                    >
                      Move to {STATUS_LABELS[next]}
                    </Button>
                  ))}
                </div>
              </div>
            ) : null}

            {canAssign ? (
              <div className="space-y-2 border-t border-[var(--bt-border-subtle)] pt-3">
                <label
                  htmlFor="assign-user"
                  className="block text-xs font-medium text-bt-text-secondary"
                >
                  Assign Investigator (ADMIN)
                </label>
                <div className="flex gap-2">
                  <Select
                    id="assign-user"
                    value={selectedAssignee}
                    onChange={(e) => setSelectedAssignee(e.target.value)}
                  >
                    <option value="">Unassigned</option>
                    {assignableUsers.map((u) => (
                      <option key={u.id} value={u.id}>
                        {u.display_name} ({u.role})
                      </option>
                    ))}
                  </Select>
                  <Button
                    variant="secondary"
                    size="sm"
                    loading={busy}
                    onClick={() =>
                      void runAction(
                        () => assignInvestigation(detail.id, selectedAssignee || null, detail.version),
                        "Assignment updated.",
                      )
                    }
                  >
                    Apply
                  </Button>
                </div>
              </div>
            ) : null}

            {canClose && !isClosed && detail.allowed_next_statuses.includes("CLOSED") ? (
              <div className="space-y-2 border-t border-[var(--bt-border-subtle)] pt-3">
                <label
                  htmlFor="close-reason"
                  className="block text-xs font-medium text-bt-text-secondary"
                >
                  Close Investigation
                </label>
                <Textarea
                  id="close-reason"
                  value={closureReason}
                  onChange={(e) => setClosureReason(e.target.value)}
                  placeholder="Enter factual closure reason (minimum 5 characters)…"
                />
                <Button
                  variant="danger"
                  size="sm"
                  loading={busy}
                  disabled={closureReason.trim().length < 5}
                  onClick={() =>
                    void runAction(
                      () => closeInvestigation(detail.id, closureReason.trim(), detail.version),
                      "Investigation closed.",
                    )
                  }
                >
                  Close Investigation
                </Button>
              </div>
            ) : null}

            {canReopen && isClosed ? (
              <div className="border-t border-[var(--bt-border-subtle)] pt-3">
                <Button
                  variant="primary"
                  size="sm"
                  loading={busy}
                  onClick={() =>
                    void runAction(
                      () => reopenInvestigation(detail.id, detail.version),
                      "Investigation reopened.",
                    )
                  }
                >
                  Reopen Investigation (ADMIN)
                </Button>
              </div>
            ) : null}

            {!canWrite && !canAssign && !canClose && !canReopen ? (
              <p className="text-xs text-[var(--bt-text-muted)]">
                Read-only access. Lifecycle and assignment controls require elevated permissions.
              </p>
            ) : null}
          </div>
        </Panel>
      </ResponsiveGrid>

      <Panel
        title="Investigative Modules"
        description="Honest module status — no blockchain analysis has been executed yet."
      >
        <ResponsiveGrid columns={2}>
          <EmptyState
            title="No wallets associated"
            description="Suspect wallet intake and validation will be implemented in a subsequent phase."
          />
          <EmptyState
            title="No transactions analyzed"
            description="Blockchain provider integration and multi-hop tracing are not yet connected."
          />
        </ResponsiveGrid>
      </Panel>

      <Panel
        title="Audit History (Append-Only)"
        description="Application-level record of persisted case mutations."
      >
        {audit.length === 0 ? (
          <EmptyState
            title="No audit events"
            description="Audit events are generated automatically by backend investigation actions."
          />
        ) : (
          <ul className="space-y-2">
            {audit.map((ev) => (
              <li
                key={ev.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--bt-radius-md)] border border-[var(--bt-border-subtle)] bg-[var(--bt-surface-muted)] px-3 py-2 text-xs"
              >
                <div className="flex flex-wrap items-center gap-2">
                  <Badge tone="neutral">{ev.event_type}</Badge>
                  <span className="text-[var(--bt-text-primary)]">
                    {ev.actor ? ev.actor.display_name : "System"}
                  </span>
                </div>
                <TimestampDisplay isoTimestamp={ev.created_at} />
              </li>
            ))}
          </ul>
        )}
      </Panel>
    </PageContainer>
  );
}
