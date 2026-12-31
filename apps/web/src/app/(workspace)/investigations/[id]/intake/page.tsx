"use client";

import type {
  ChainNetwork,
  IndicatorType,
  IntakeDetail,
  IntakeListItem,
  IntakeProcessingEvent,
  LossConfidence,
  WalletRole,
} from "@blocktrace/shared-types";
import {
  Alert,
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Input,
  IntegrityStateBanner,
  LoadingIndicator,
  MonoValue,
  NetworkLabel,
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
import { useCallback, useEffect, useRef, useState, type FormEvent } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import {
  addIntakeIndicator,
  addIntakeTransaction,
  addIntakeWallet,
  ApiRequestError,
  createIntakeDraft,
  fetchIntakeAudit,
  fetchIntakeDetail,
  getEvidenceDownloadUrl,
  listInvestigationIntakes,
  rejectIntake,
  transitionIntakeAction,
  uploadIntakeEvidence,
} from "@/lib/api-client";
import { hasClientPermission } from "@/lib/auth-helpers";

export default function InvestigationIntakePage() {
  const params = useParams<{ id: string }>();
  const investigationId = params?.id ?? "";
  const { permissions } = useAuth();
  const canWrite = hasClientPermission(permissions, "investigations:write");

  const [items, setItems] = useState<IntakeListItem[]>([]);
  const [selected, setSelected] = useState<IntakeDetail | null>(null);
  const [events, setEvents] = useState<IntakeProcessingEvent[]>([]);
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [message, setMessage] = useState<string | null>(null);

  // Create draft fields
  const [description, setDescription] = useState("");
  const [reporterName, setReporterName] = useState("");
  const [contactEmail, setContactEmail] = useState("");
  const [country, setCountry] = useState("");
  const [jurisdiction, setJurisdiction] = useState("");
  const [lossAmount, setLossAmount] = useState("");
  const [lossCurrency, setLossCurrency] = useState("USD");
  const [lossConfidence, setLossConfidence] = useState<LossConfidence>("UNKNOWN");

  // Sub-item fields
  const [walletNetwork, setWalletNetwork] = useState<ChainNetwork>("ethereum");
  const [walletAddress, setWalletAddress] = useState("");
  const [walletRole, setWalletRole] = useState<WalletRole>("SUSPECT");
  const [walletExchange, setWalletExchange] = useState("");

  const [txNetwork, setTxNetwork] = useState<ChainNetwork>("ethereum");
  const [txHash, setTxHash] = useState("");
  const [txAmount, setTxAmount] = useState("");
  const [txCurrency, setTxCurrency] = useState("");

  const [indicatorType, setIndicatorType] = useState<IndicatorType>("DOMAIN");
  const [indicatorValue, setIndicatorValue] = useState("");
  const [rejectReason, setRejectReason] = useState("");
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const fileInputRef = useRef<HTMLInputElement>(null);

  const loadList = useCallback(async () => {
    if (!investigationId) return;
    setLoading(true);
    setError(null);
    try {
      const list = await listInvestigationIntakes(investigationId);
      setItems(list.items);
      if (list.items.length > 0 && !selected) {
        const firstId = list.items[0]?.id;
        if (firstId) {
          const [detail, audit] = await Promise.all([
            fetchIntakeDetail(firstId),
            fetchIntakeAudit(firstId),
          ]);
          setSelected(detail);
          setEvents(audit);
        }
      }
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Unable to load intakes.");
    } finally {
      setLoading(false);
    }
  }, [investigationId, selected]);

  useEffect(() => {
    void loadList();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [investigationId]);

  const selectIntake = async (intakeId: string) => {
    setBusy(true);
    setError(null);
    try {
      const [detail, audit] = await Promise.all([
        fetchIntakeDetail(intakeId),
        fetchIntakeAudit(intakeId),
      ]);
      setSelected(detail);
      setEvents(audit);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Unable to load intake.");
    } finally {
      setBusy(false);
    }
  };

  const refreshSelected = async (intakeId: string) => {
    const [list, detail, audit] = await Promise.all([
      listInvestigationIntakes(investigationId),
      fetchIntakeDetail(intakeId),
      fetchIntakeAudit(intakeId),
    ]);
    setItems(list.items);
    setSelected(detail);
    setEvents(audit);
  };

  const handleCreateDraft = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const created = await createIntakeDraft({
        investigation_id: investigationId,
        incident_description: description.trim(),
        reporter_name: reporterName.trim() || null,
        contact_email: contactEmail.trim() || null,
        country: country.trim() || null,
        jurisdiction: jurisdiction.trim() || null,
        reported_loss_amount: lossAmount.trim() || null,
        reported_loss_currency: lossAmount.trim() ? lossCurrency.trim().toUpperCase() : null,
        loss_confidence: lossConfidence,
      });
      setDescription("");
      setReporterName("");
      setContactEmail("");
      setLossAmount("");
      await refreshSelected(created.id);
      setMessage(`Draft ${created.reference_id} created.`);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to create draft.");
    } finally {
      setBusy(false);
    }
  };

  const handleAddWallet = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const w = await addIntakeWallet(selected.id, {
        network: walletNetwork,
        reported_address: walletAddress,
        wallet_role: walletRole,
        reported_exchange_name: walletExchange.trim() || null,
      });
      setWalletAddress("");
      setWalletExchange("");
      await refreshSelected(selected.id);
      setMessage(`Wallet recorded (${w.verification_status}).`);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to add wallet.");
    } finally {
      setBusy(false);
    }
  };

  const handleAddTx = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const tx = await addIntakeTransaction(selected.id, {
        network: txNetwork,
        reported_tx_hash: txHash,
        reported_amount: txAmount.trim() || null,
        reported_currency: txCurrency.trim() || null,
      });
      setTxHash("");
      setTxAmount("");
      setTxCurrency("");
      await refreshSelected(selected.id);
      setMessage(`Transaction recorded (${tx.verification_status}).`);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to add transaction.");
    } finally {
      setBusy(false);
    }
  };

  const handleAddIndicator = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!selected) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      await addIntakeIndicator(selected.id, {
        indicator_type: indicatorType,
        reported_value: indicatorValue.trim(),
      });
      setIndicatorValue("");
      await refreshSelected(selected.id);
      setMessage("Indicator added (UNVERIFIED).");
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Failed to add indicator.");
    } finally {
      setBusy(false);
    }
  };

  const handleUploadEvidence = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (!selected || !selectedFile) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const att = await uploadIntakeEvidence(selected.id, selectedFile);
      setSelectedFile(null);
      if (fileInputRef.current) {
        fileInputRef.current.value = "";
      }
      await refreshSelected(selected.id);
      setMessage(`Evidence uploaded (SHA-256: ${att.sha256_digest.slice(0, 12)}…).`);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Evidence upload failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleTransition = async (action: "submit" | "review" | "accept" | "link") => {
    if (!selected) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await transitionIntakeAction(selected.id, action, selected.version);
      await refreshSelected(updated.id);
      setMessage(`Intake transitioned to ${updated.status}.`);
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Transition failed.");
    } finally {
      setBusy(false);
    }
  };

  const handleReject = async () => {
    if (!selected || rejectReason.trim().length < 5) return;
    setBusy(true);
    setError(null);
    setMessage(null);
    try {
      const updated = await rejectIntake(selected.id, rejectReason.trim(), selected.version);
      setRejectReason("");
      await refreshSelected(updated.id);
      setMessage("Intake rejected.");
    } catch (err) {
      setError(err instanceof ApiRequestError ? err.message : "Rejection failed.");
    } finally {
      setBusy(false);
    }
  };

  if (loading) {
    return (
      <PageContainer className="flex min-h-[40vh] items-center justify-center">
        <LoadingIndicator label="Loading victim intake workspace…" />
      </PageContainer>
    );
  }

  return (
    <PageContainer className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="neutral">Victim Intelligence Intake</Badge>
        <ProvenanceBadge status="UNAVAILABLE" />
      </div>

      <SectionHeader
        title="Victim Intelligence Intake"
        description="Capture structured victim-reported wallets, transactions, indicators, and supporting evidence."
        actions={
          <Link
            href={`/investigations/${investigationId}`}
            className="inline-flex h-9 items-center justify-center rounded-[var(--bt-radius-md)] border border-[var(--bt-border-default)] px-4 text-sm font-medium text-[var(--bt-text-secondary)] hover:bg-[var(--bt-surface-elevated)]"
          >
            Back to Case
          </Link>
        }
      />

      <IntegrityStateBanner
        kind="unverified_attribution"
        detail="Submitted wallet addresses, transaction hashes, and exchange names are victim-reported until independently verified against live blockchain providers."
      />

      {message ? <Alert tone="success" title={message} /> : null}
      {error ? <ErrorState title="Intake error" description={error} /> : null}

      {canWrite ? (
        <Panel title="Create New Intake Draft" description="Minimize PII. Never submit private keys or seed phrases.">
          <form onSubmit={(e) => void handleCreateDraft(e)} className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="intake-desc" className="text-xs font-medium text-bt-text-secondary">
                Incident description *
              </label>
              <Textarea
                id="intake-desc"
                required
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Describe the reported fraud incident…"
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="intake-name" className="text-xs font-medium text-bt-text-secondary">
                Reporter name (optional)
              </label>
              <Input
                id="intake-name"
                value={reporterName}
                onChange={(e) => setReporterName(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="intake-email" className="text-xs font-medium text-bt-text-secondary">
                Contact email (optional)
              </label>
              <Input
                id="intake-email"
                type="email"
                value={contactEmail}
                onChange={(e) => setContactEmail(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="intake-country" className="text-xs font-medium text-bt-text-secondary">
                Country
              </label>
              <Input id="intake-country" value={country} onChange={(e) => setCountry(e.target.value)} />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="intake-juris" className="text-xs font-medium text-bt-text-secondary">
                Jurisdiction
              </label>
              <Input
                id="intake-juris"
                value={jurisdiction}
                onChange={(e) => setJurisdiction(e.target.value)}
              />
            </div>
            <div className="space-y-1.5">
              <label htmlFor="intake-loss" className="text-xs font-medium text-bt-text-secondary">
                Reported loss amount
              </label>
              <Input
                id="intake-loss"
                monospace
                value={lossAmount}
                onChange={(e) => setLossAmount(e.target.value)}
                placeholder="Decimal up to 4 places"
              />
            </div>
            <div className="grid grid-cols-2 gap-2">
              <div className="space-y-1.5">
                <label htmlFor="intake-curr" className="text-xs font-medium text-bt-text-secondary">
                  Currency
                </label>
                <Input
                  id="intake-curr"
                  monospace
                  value={lossCurrency}
                  onChange={(e) => setLossCurrency(e.target.value)}
                />
              </div>
              <div className="space-y-1.5">
                <label htmlFor="intake-conf" className="text-xs font-medium text-bt-text-secondary">
                  Confidence
                </label>
                <Select
                  id="intake-conf"
                  value={lossConfidence}
                  onChange={(e) => setLossConfidence(e.target.value as LossConfidence)}
                >
                  <option value="UNKNOWN">Unknown</option>
                  <option value="ESTIMATED">Estimated</option>
                  <option value="CONFIRMED">Confirmed</option>
                </Select>
              </div>
            </div>
            <div className="flex justify-end sm:col-span-2">
              <Button type="submit" variant="primary" loading={busy}>
                Save Draft
              </Button>
            </div>
          </form>
        </Panel>
      ) : null}

      <Panel title={`Submissions (${items.length})`}>
        {items.length === 0 ? (
          <EmptyState
            title="No intake submissions yet"
            description="Create a draft submission above to begin capturing victim-reported intelligence."
          />
        ) : (
          <div className="flex flex-wrap gap-2">
            {items.map((item) => (
              <button
                key={item.id}
                type="button"
                onClick={() => void selectIntake(item.id)}
                className={[
                  "rounded-[var(--bt-radius-md)] border px-3 py-2 text-left text-xs transition-colors",
                  selected?.id === item.id
                    ? "border-[var(--bt-accent-primary)] bg-[var(--bt-accent-primary-muted)]"
                    : "border-[var(--bt-border-default)] bg-[var(--bt-surface-muted)] hover:bg-[var(--bt-surface-elevated)]",
                ].join(" ")}
              >
                <p className="font-mono font-semibold text-bt-text-primary">{item.reference_id}</p>
                <p className="mt-0.5 text-[11px] text-bt-text-muted">
                  {item.status} · {item.wallet_count} wallets · {item.transaction_count} txs
                </p>
              </button>
            ))}
          </div>
        )}
      </Panel>

      {selected ? (
        <div className="space-y-6">
          <Panel
            title={`${selected.reference_id} — ${selected.status}`}
            description={`Version v${selected.version} · Provenance: ${selected.provenance_status}`}
            actions={
              canWrite ? (
                <div className="flex flex-wrap gap-2">
                  {selected.status === "DRAFT" ? (
                    <Button size="sm" loading={busy} onClick={() => void handleTransition("submit")}>
                      Submit
                    </Button>
                  ) : null}
                  {selected.status === "SUBMITTED" ? (
                    <Button size="sm" loading={busy} onClick={() => void handleTransition("review")}>
                      Start Review
                    </Button>
                  ) : null}
                  {selected.status === "UNDER_REVIEW" ? (
                    <Button size="sm" loading={busy} onClick={() => void handleTransition("accept")}>
                      Accept
                    </Button>
                  ) : null}
                  {selected.status === "ACCEPTED" ? (
                    <Button size="sm" loading={busy} onClick={() => void handleTransition("link")}>
                      Link to Investigation
                    </Button>
                  ) : null}
                </div>
              ) : null
            }
          >
            <div className="space-y-3 text-xs text-bt-text-secondary">
              <p className="whitespace-pre-wrap text-bt-text-primary">{selected.incident_description}</p>
              {selected.rejection_reason ? (
                <Alert tone="critical" title="Rejection reason" description={selected.rejection_reason} />
              ) : null}
              {canWrite && selected.status === "UNDER_REVIEW" ? (
                <div className="flex flex-wrap gap-2 border-t border-[var(--bt-border-subtle)] pt-3">
                  <Input
                    placeholder="Rejection reason (min 5 chars)…"
                    value={rejectReason}
                    onChange={(e) => setRejectReason(e.target.value)}
                    className="max-w-sm"
                  />
                  <Button
                    variant="danger"
                    size="sm"
                    disabled={rejectReason.trim().length < 5}
                    loading={busy}
                    onClick={() => void handleReject()}
                  >
                    Reject
                  </Button>
                </div>
              ) : null}
            </div>
          </Panel>

          <ResponsiveGrid columns={2}>
            <Panel title={`Reported Wallets (${selected.wallets.length})`}>
              <div className="space-y-3">
                {canWrite && selected.status !== "REJECTED" && selected.status !== "LINKED_TO_INVESTIGATION" ? (
                  <form onSubmit={(e) => void handleAddWallet(e)} className="grid gap-2">
                    <div className="grid grid-cols-2 gap-2">
                      <Select
                        value={walletNetwork}
                        onChange={(e) => setWalletNetwork(e.target.value as ChainNetwork)}
                      >
                        <option value="ethereum">Ethereum</option>
                        <option value="bitcoin">Bitcoin</option>
                        <option value="polygon">Polygon</option>
                        <option value="bsc">BNB Chain</option>
                        <option value="arbitrum">Arbitrum</option>
                      </Select>
                      <Select
                        value={walletRole}
                        onChange={(e) => setWalletRole(e.target.value as WalletRole)}
                      >
                        <option value="SUSPECT">Suspect</option>
                        <option value="VICTIM">Victim</option>
                        <option value="OTHER">Other</option>
                      </Select>
                    </div>
                    <Input
                      monospace
                      required
                      placeholder="Wallet address (verbatim)"
                      value={walletAddress}
                      onChange={(e) => setWalletAddress(e.target.value)}
                    />
                    <Input
                      placeholder="Reported exchange name (optional)"
                      value={walletExchange}
                      onChange={(e) => setWalletExchange(e.target.value)}
                    />
                    <Button type="submit" variant="secondary" size="sm" loading={busy}>
                      Add Wallet
                    </Button>
                  </form>
                ) : null}
                {selected.wallets.map((w) => (
                  <div
                    key={w.id}
                    className="space-y-1 rounded-[var(--bt-radius-md)] border border-[var(--bt-border-subtle)] bg-[var(--bt-surface-muted)] p-2.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <NetworkLabel network={w.network} />
                      <Badge tone="neutral">{w.wallet_role}</Badge>
                      <Badge tone={w.verification_status === "FORMAT_VALID" ? "info" : "warning"}>
                        {w.verification_status}
                      </Badge>
                    </div>
                    <MonoValue value={w.reported_address} />
                    {w.reported_exchange_name ? (
                      <p className="text-[11px] text-bt-text-muted">
                        Victim-reported exchange: {w.reported_exchange_name} (unverified)
                      </p>
                    ) : null}
                  </div>
                ))}
              </div>
            </Panel>

            <Panel title={`Reported Transactions (${selected.transactions.length})`}>
              <div className="space-y-3">
                {canWrite && selected.status !== "REJECTED" && selected.status !== "LINKED_TO_INVESTIGATION" ? (
                  <form onSubmit={(e) => void handleAddTx(e)} className="grid gap-2">
                    <Select
                      value={txNetwork}
                      onChange={(e) => setTxNetwork(e.target.value as ChainNetwork)}
                    >
                      <option value="ethereum">Ethereum</option>
                      <option value="bitcoin">Bitcoin</option>
                      <option value="polygon">Polygon</option>
                      <option value="bsc">BNB Chain</option>
                      <option value="arbitrum">Arbitrum</option>
                    </Select>
                    <Input
                      monospace
                      required
                      placeholder="Transaction hash (verbatim)"
                      value={txHash}
                      onChange={(e) => setTxHash(e.target.value)}
                    />
                    <div className="grid grid-cols-2 gap-2">
                      <Input
                        monospace
                        placeholder="Amount"
                        value={txAmount}
                        onChange={(e) => setTxAmount(e.target.value)}
                      />
                      <Input
                        monospace
                        placeholder="Asset/currency"
                        value={txCurrency}
                        onChange={(e) => setTxCurrency(e.target.value)}
                      />
                    </div>
                    <Button type="submit" variant="secondary" size="sm" loading={busy}>
                      Add Transaction
                    </Button>
                  </form>
                ) : null}
                {selected.transactions.map((tx) => (
                  <div
                    key={tx.id}
                    className="space-y-1 rounded-[var(--bt-radius-md)] border border-[var(--bt-border-subtle)] bg-[var(--bt-surface-muted)] p-2.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center gap-2">
                      <NetworkLabel network={tx.network} />
                      <Badge tone={tx.verification_status === "FORMAT_VALID" ? "info" : "warning"}>
                        {tx.verification_status}
                      </Badge>
                    </div>
                    <MonoValue value={tx.reported_tx_hash} truncate />
                  </div>
                ))}
              </div>
            </Panel>
          </ResponsiveGrid>

          <ResponsiveGrid columns={2}>
            <Panel title={`Indicators (${selected.indicators.length})`}>
              <div className="space-y-3">
                {canWrite && selected.status !== "REJECTED" && selected.status !== "LINKED_TO_INVESTIGATION" ? (
                  <form onSubmit={(e) => void handleAddIndicator(e)} className="grid gap-2">
                    <Select
                      value={indicatorType}
                      onChange={(e) => setIndicatorType(e.target.value as IndicatorType)}
                    >
                      <option value="DOMAIN">Domain</option>
                      <option value="URL">URL</option>
                      <option value="EMAIL">Email</option>
                      <option value="PHONE">Phone</option>
                      <option value="SOCIAL_HANDLE">Social Handle</option>
                      <option value="IMPERSONATED_ENTITY">Impersonated Entity</option>
                      <option value="SCAM_TECHNIQUE">Scam Technique</option>
                      <option value="OTHER">Other</option>
                    </Select>
                    <Input
                      required
                      placeholder="Indicator value"
                      value={indicatorValue}
                      onChange={(e) => setIndicatorValue(e.target.value)}
                    />
                    <Button type="submit" variant="secondary" size="sm" loading={busy}>
                      Add Indicator
                    </Button>
                  </form>
                ) : null}
                {selected.indicators.map((ind) => (
                  <div
                    key={ind.id}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-[var(--bt-radius-md)] border border-[var(--bt-border-subtle)] bg-[var(--bt-surface-muted)] px-3 py-2 text-xs"
                  >
                    <span className="truncate text-bt-text-primary">{ind.reported_value}</span>
                    <Badge tone="neutral">{ind.indicator_type}</Badge>
                  </div>
                ))}
              </div>
            </Panel>

            <Panel title={`Evidence Attachments (${selected.evidence_attachments.length})`}>
              <div className="space-y-3">
                {canWrite && selected.status !== "REJECTED" && selected.status !== "LINKED_TO_INVESTIGATION" ? (
                  <form onSubmit={(e) => void handleUploadEvidence(e)} className="space-y-2">
                    <input
                      ref={fileInputRef}
                      type="file"
                      accept=".png,.jpg,.jpeg,.pdf,.txt,.csv,.json,.eml"
                      onChange={(e) => setSelectedFile(e.target.files?.[0] ?? null)}
                      className="block w-full text-xs text-bt-text-secondary"
                    />
                    <Button
                      type="submit"
                      variant="secondary"
                      size="sm"
                      disabled={!selectedFile}
                      loading={busy}
                    >
                      Upload Evidence
                    </Button>
                  </form>
                ) : null}
                {selected.evidence_attachments.map((att) => (
                  <div
                    key={att.id}
                    className="space-y-1.5 rounded-[var(--bt-radius-md)] border border-[var(--bt-border-subtle)] bg-[var(--bt-surface-muted)] p-2.5 text-xs"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <p className="font-medium text-bt-text-primary">{att.original_filename}</p>
                      <a
                        href={getEvidenceDownloadUrl(selected.id, att.id)}
                        rel="noopener"
                        className="font-mono text-[11px] text-[var(--bt-accent-primary)] hover:underline"
                      >
                        Download ({att.size_bytes} B)
                      </a>
                    </div>
                    <p className="break-all font-mono text-[10px] text-bt-text-muted">
                      SHA-256: {att.sha256_digest}
                    </p>
                  </div>
                ))}
              </div>
            </Panel>
          </ResponsiveGrid>

          <Panel
            title="Intake Audit History (Append-Only)"
            description="Per-intake SHA-256 hash-chained events (separate from investigation chains)."
          >
            {events.length === 0 ? (
              <EmptyState title="No events recorded" description="Actions are logged server-side." />
            ) : (
              <ul className="space-y-2">
                {events.map((ev) => {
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
                      </div>
                      <TimestampDisplay isoTimestamp={ev.created_at} />
                    </li>
                  );
                })}
              </ul>
            )}
          </Panel>
        </div>
      ) : null}
    </PageContainer>
  );
}
