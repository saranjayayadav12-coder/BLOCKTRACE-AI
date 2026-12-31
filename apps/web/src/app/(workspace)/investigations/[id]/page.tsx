"use client";

import type {
  ChainNetwork,
  IntakeListItem,
  InvestigationAuditEvent,
  InvestigationDetail,
  InvestigationPriority,
  InvestigationSeverity,
  InvestigationWalletLink,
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
  fetchInvestigationWallets,
  linkWalletToInvestigation,
  listInvestigationIntakes,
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
import {
  SUPPORTED_WALLET_NETWORKS,
  buildLinkWalletPayload,
  buildWalletWorkspaceHref,
  deriveLinkedWalletsKpi,
  formatWalletLinkError,
  isWalletAlreadyLinked,
  validateWalletLinkInput,
} from "@/lib/wallet-helpers";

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

  const [linkedWallets, setLinkedWallets] = useState<InvestigationWalletLink[]>([]);
  const [intakes, setIntakes] = useState<IntakeListItem[]>([]);
  const [walletsLoading, setWalletsLoading] = useState(false);
  const [walletsError, setWalletsError] = useState<string | null>(null);
  const [walletNetwork, setWalletNetwork] = useState<ChainNetwork>("ethereum");
  const [walletAddress, setWalletAddress] = useState("");
  const [walletIntakeId, setWalletIntakeId] = useState("");
  const [walletNotes, setWalletNotes] = useState("");
  const [walletBusy, setWalletBusy] = useState(false);
  const [walletFormError, setWalletFormError] = useState<string | null>(null);
  const [walletFormMessage, setWalletFormMessage] = useState<string | null>(null);

  const loadWallets = useCallback(async () => {
    if (!id) return;
    setWalletsLoading(true);
    setWalletsError(null);
    try {
      const [walletRows, intakeRes] = await Promise.all([
        fetchInvestigationWallets(id),
        listInvestigationIntakes(id).catch(() => ({ items: [] as IntakeListItem[] })),
      ]);
      setLinkedWallets(walletRows);
      setIntakes(intakeRes.items);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setWalletsError(formatWalletLinkError(err.status, err.message));
      } else {
        setWalletsError("Unable to load linked wallets.");
      }
    } finally {
      setWalletsLoading(false);
    }
  }, [id]);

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
      void loadWallets();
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
  }, [id, canAssign, loadWallets]);

  const handleLinkWallet = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (!id || walletBusy) return;
    setWalletFormError(null);
    setWalletFormMessage(null);

    if (!canWrite) {
      setWalletFormError("Permission denied: linking wallets requires investigations:write.");
      return;
    }

    const validation = validateWalletLinkInput(walletNetwork, walletAddress);
    if (!validation.valid) {
      setWalletFormError(validation.error);
      return;
    }

    if (isWalletAlreadyLinked(linkedWallets, walletNetwork, validation.normalized)) {
      setWalletFormError("This wallet is already linked to this investigation.");
      return;
    }

    setWalletBusy(true);
    try {
      const payload = buildLinkWalletPayload({
        network: walletNetwork,
        address: validation.normalized,
        intakeId: walletIntakeId || null,
        notes: walletNotes,
      });
      await linkWalletToInvestigation(id, payload);
      setWalletAddress("");
      setWalletIntakeId("");
      setWalletNotes("");
      setWalletFormMessage("Wallet linked and synchronized with the blockchain provider.");
      const [updatedWallets, updatedAudit] = await Promise.all([
        fetchInvestigationWallets(id),
        fetchInvestigationAudit(id),
      ]);
      setLinkedWallets(updatedWallets);
      setAudit(updatedAudit);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setWalletFormError(formatWalletLinkError(err.status, err.message));
      } else {
        setWalletFormError("Unable to link wallet to investigation.");
      }
    } finally {
      setWalletBusy(false);
    }
  };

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
        {(() => {
          const kpi = deriveLinkedWalletsKpi(linkedWallets, {
            loading: walletsLoading,
            error: walletsError,
          });
          return (
            <MetricDisplay
              label="Linked Wallets"
              value={kpi.count}
              supportingText={kpi.supportingText}
              badge={
                kpi.provenanceStatus ? (
                  <ProvenanceBadge status={kpi.provenanceStatus} />
                ) : undefined
              }
            />
          );
        })()}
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
        title="Linked Wallets & Intelligence"
        description="Real blockchain wallets associated with this investigation (Phase 07). Linking a wallet emits a hash-chained WALLET_LINKED audit event."
      >
        <div className="space-y-4">
          {walletsError ? (
            <Alert tone="warning" title="Wallet lookup error" description={walletsError} />
          ) : null}

          {walletsLoading ? (
            <LoadingIndicator label="Loading linked wallets…" />
          ) : linkedWallets.length === 0 ? (
            <EmptyState
              title="No wallets linked yet"
              description="Link a reported Bitcoin or EVM wallet address below to retrieve live intelligence and attach it to this case."
            />
          ) : (
            <div className="overflow-x-auto">
              <table className="w-full min-w-[680px] text-left text-xs">
                <thead className="border-b border-[var(--bt-border-subtle)] text-[var(--bt-text-muted)]">
                  <tr>
                    <th className="px-3 py-2">Network</th>
                    <th className="px-3 py-2">Address</th>
                    <th className="px-3 py-2">Balance</th>
                    <th className="px-3 py-2">Role</th>
                    <th className="px-3 py-2">Provenance</th>
                    <th className="px-3 py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-[var(--bt-border-subtle)]">
                  {linkedWallets.map((item) => (
                    <tr key={item.id}>
                      <td className="px-3 py-2 uppercase">{item.wallet.network}</td>
                      <td className="px-3 py-2">
                        <MonoValue value={item.wallet.address_original} />
                      </td>
                      <td className="px-3 py-2 font-mono">
                        {item.wallet.balance_decimal !== null
                          ? `${item.wallet.balance_decimal} ${item.wallet.native_symbol}`
                          : "UNAVAILABLE"}
                      </td>
                      <td className="px-3 py-2">
                        <Badge tone="neutral">{item.role_label}</Badge>
                      </td>
                      <td className="px-3 py-2">
                        <ProvenanceBadge status={item.wallet.provenance_status} />
                      </td>
                      <td className="px-3 py-2">
                        <Link
                          href={buildWalletWorkspaceHref(
                            item.wallet.network,
                            item.wallet.address_original,
                          )}
                          className="font-medium text-bt-accent hover:underline"
                        >
                          Open Intelligence →
                        </Link>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {canWrite ? (
            <form
              onSubmit={(e) => void handleLinkWallet(e)}
              className="space-y-3 border-t border-[var(--bt-border-subtle)] pt-4"
            >
              <p className="text-xs font-medium text-bt-text-secondary">
                Link Wallet to Investigation
              </p>
              {walletFormError ? (
                <Alert tone="warning" title="Cannot link wallet" description={walletFormError} />
              ) : null}
              {walletFormMessage ? (
                <Alert tone="info" title="Wallet linked" description={walletFormMessage} />
              ) : null}
              <div className="grid gap-3 md:grid-cols-3">
                <div className="space-y-1">
                  <label
                    htmlFor="link-wallet-network"
                    className="block text-xs font-medium text-bt-text-secondary"
                  >
                    Network
                  </label>
                  <Select
                    id="link-wallet-network"
                    name="wallet_network"
                    value={walletNetwork}
                    disabled={walletBusy}
                    onChange={(e) => {
                      setWalletNetwork(e.target.value as ChainNetwork);
                      setWalletFormError(null);
                    }}
                  >
                    {SUPPORTED_WALLET_NETWORKS.map((net) => (
                      <option key={net.value} value={net.value}>
                        {net.label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div className="space-y-1">
                  <label
                    htmlFor="link-wallet-address"
                    className="block text-xs font-medium text-bt-text-secondary"
                  >
                    Wallet Address
                  </label>
                  <Input
                    id="link-wallet-address"
                    name="wallet_address"
                    monospace
                    disabled={walletBusy}
                    value={walletAddress}
                    onChange={(e) => {
                      setWalletAddress(e.target.value);
                      setWalletFormError(null);
                    }}
                    placeholder={
                      walletNetwork === "bitcoin" ? "bc1... or 1..." : "0x..."
                    }
                  />
                </div>
                <div className="space-y-1">
                  <label
                    htmlFor="link-wallet-intake-id"
                    className="block text-xs font-medium text-bt-text-secondary"
                  >
                    Intake Submission (Optional)
                  </label>
                  <Select
                    id="link-wallet-intake-id"
                    name="intake_id"
                    value={walletIntakeId}
                    disabled={walletBusy}
                    onChange={(e) => setWalletIntakeId(e.target.value)}
                  >
                    <option value="">No intake linked (optional)</option>
                    {intakes.map((intake) => (
                      <option key={intake.id} value={intake.id}>
                        {intake.reference_id} ({intake.status})
                      </option>
                    ))}
                  </Select>
                </div>
              </div>
              <div className="flex flex-wrap items-end gap-3">
                <div className="flex-1 space-y-1">
                  <label
                    htmlFor="link-wallet-notes"
                    className="block text-xs font-medium text-bt-text-secondary"
                  >
                    Forensic Notes (Optional)
                  </label>
                  <Input
                    id="link-wallet-notes"
                    name="wallet_notes"
                    disabled={walletBusy}
                    value={walletNotes}
                    onChange={(e) => setWalletNotes(e.target.value)}
                    placeholder="Optional forensic notes (e.g., reported by victim)"
                  />
                </div>
                <Button type="submit" variant="primary" size="sm" loading={walletBusy}>
                  Link Wallet
                </Button>
              </div>
            </form>
          ) : (
            <p className="border-t border-[var(--bt-border-subtle)] pt-3 text-xs text-[var(--bt-text-muted)]">
              Read-only access. Linking wallets requires investigations:write permission.
            </p>
          )}
        </div>
      </Panel>

      <Panel
        title="Audit History (Append-Only)"
        description="Per-investigation SHA-256 hash-chained events. Legacy pre-0004 entries are labeled LEGACY_UNCHAINED."
      >
        {audit.length === 0 ? (
          <EmptyState
            title="No audit events"
            description="Audit events are generated automatically by backend investigation actions."
          />
        ) : (
          <ul className="space-y-2">
            {audit.map((ev) => {
              const chainStatus = ev.chain_status ?? "LEGACY_UNCHAINED";
              const chainTone =
                chainStatus === "CHAINED_VERIFIED"
                  ? "info"
                  : chainStatus === "INVALID"
                    ? "critical"
                    : "warning";
              return (
                <li
                  key={ev.id}
                  className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--bt-radius-md)] border border-[var(--bt-border-subtle)] bg-[var(--bt-surface-muted)] px-3 py-2 text-xs"
                >
                  <div className="flex flex-wrap items-center gap-2">
                    <Badge tone="neutral">{ev.event_type}</Badge>
                    <Badge tone={chainTone} className="font-mono text-[10px]">
                      {chainStatus}
                    </Badge>
                    {ev.chain_seq !== null && ev.chain_seq !== undefined ? (
                      <span className="font-mono text-[10px] text-[var(--bt-text-muted)]">
                        #{ev.chain_seq}
                      </span>
                    ) : null}
                    {ev.event_hash ? (
                      <span className="font-mono text-[10px] text-[var(--bt-text-muted)]">
                        {ev.event_hash.slice(0, 12)}…
                      </span>
                    ) : null}
                    <span className="text-[var(--bt-text-primary)]">
                      {ev.actor ? ev.actor.display_name : "System"}
                    </span>
                  </div>
                  <TimestampDisplay isoTimestamp={ev.created_at} />
                </li>
              );
            })}
          </ul>
        )}
      </Panel>
    </PageContainer>
  );
}
