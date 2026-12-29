"use client";

import type {
  InvestigationPriority,
  InvestigationSeverity,
} from "@blocktrace/shared-types";
import {
  Alert,
  Badge,
  Button,
  Checkbox,
  Input,
  PageContainer,
  Panel,
  SectionHeader,
  Select,
  Textarea,
} from "@blocktrace/ui";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState, type FormEvent } from "react";
import { AuthGuard } from "@/components/auth/AuthGuard";
import { ApiRequestError, createInvestigation } from "@/lib/api-client";
import { validateCreateInvestigationInput } from "@/lib/investigation-helpers";

function NewInvestigationForm() {
  const router = useRouter();
  const [title, setTitle] = useState("");
  const [description, setDescription] = useState("");
  const [category, setCategory] = useState("Cryptocurrency Fraud");
  const [fraudTypology, setFraudTypology] = useState("");
  const [severity, setSeverity] = useState<InvestigationSeverity>("MEDIUM");
  const [priority, setPriority] = useState<InvestigationPriority>("P3");
  const [openImmediately, setOpenImmediately] = useState(true);
  const [victimReference, setVictimReference] = useState("");
  const [incidentDescription, setIncidentDescription] = useState("");
  const [reportedLossAmount, setReportedLossAmount] = useState("");
  const [reportedLossCurrency, setReportedLossCurrency] = useState("USD");
  const [reportingChannel, setReportingChannel] = useState("");

  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const validationError = validateCreateInvestigationInput({
      title,
      description,
      category,
      reportedLossAmount,
      reportedLossCurrency,
    });
    if (validationError) {
      setError(validationError);
      return;
    }

    setError(null);
    setSubmitting(true);
    try {
      const created = await createInvestigation({
        title: title.trim(),
        description: description.trim(),
        category: category.trim(),
        fraud_typology: fraudTypology.trim() || null,
        severity,
        priority,
        open_immediately: openImmediately,
        victim_reference: victimReference.trim() || null,
        incident_description: incidentDescription.trim() || null,
        reported_loss_amount: reportedLossAmount.trim() || null,
        reported_loss_currency: reportedLossAmount.trim()
          ? reportedLossCurrency.trim().toUpperCase()
          : null,
        reporting_channel: reportingChannel.trim() || null,
      });
      router.push(`/investigations/${created.id}`);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setError(err.message);
      } else {
        setError("Unable to create investigation. Verify the backend API is running.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <PageContainer className="max-w-4xl space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="neutral">Case Management</Badge>
      </div>

      <SectionHeader
        title="New Investigation"
        description="Create a persisted investigation record. A unique reference ID is generated server-side."
        actions={
          <Link
            href="/investigations"
            className="inline-flex h-9 items-center justify-center rounded-[var(--bt-radius-md)] border border-[var(--bt-border-default)] px-4 text-sm font-medium text-[var(--bt-text-secondary)] hover:bg-[var(--bt-surface-elevated)]"
          >
            Back to List
          </Link>
        }
      />

      <Alert
        tone="warning"
        title="Data minimization notice"
        description="Never enter cryptocurrency private keys, seed phrases, passwords, or unnecessary victim personally identifiable information."
      />

      {error ? <Alert tone="critical" title="Creation failed" description={error} /> : null}

      <form onSubmit={(e) => void handleSubmit(e)} noValidate className="space-y-6">
        <Panel title="Case Identity & Classification" description="Required fields marked with *.">
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="inv-title" className="text-xs font-medium text-bt-text-secondary">
                Investigation title *
              </label>
              <Input
                id="inv-title"
                required
                disabled={submitting}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="Brief factual case title"
              />
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <label htmlFor="inv-desc" className="text-xs font-medium text-bt-text-secondary">
                Case description *
              </label>
              <Textarea
                id="inv-desc"
                required
                disabled={submitting}
                value={description}
                onChange={(e) => setDescription(e.target.value)}
                placeholder="Summarize the reported incident and investigative scope."
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="inv-category" className="text-xs font-medium text-bt-text-secondary">
                Category *
              </label>
              <Input
                id="inv-category"
                required
                disabled={submitting}
                value={category}
                onChange={(e) => setCategory(e.target.value)}
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="inv-typology" className="text-xs font-medium text-bt-text-secondary">
                Fraud typology (optional)
              </label>
              <Input
                id="inv-typology"
                disabled={submitting}
                value={fraudTypology}
                onChange={(e) => setFraudTypology(e.target.value)}
                placeholder="e.g., Investment scam, phishing, ransomware"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="inv-severity" className="text-xs font-medium text-bt-text-secondary">
                Severity
              </label>
              <Select
                id="inv-severity"
                disabled={submitting}
                value={severity}
                onChange={(e) => setSeverity(e.target.value as InvestigationSeverity)}
              >
                <option value="LOW">Low</option>
                <option value="MEDIUM">Medium</option>
                <option value="HIGH">High</option>
                <option value="CRITICAL">Critical</option>
              </Select>
            </div>

            <div className="space-y-1.5">
              <label htmlFor="inv-priority" className="text-xs font-medium text-bt-text-secondary">
                Priority
              </label>
              <Select
                id="inv-priority"
                disabled={submitting}
                value={priority}
                onChange={(e) => setPriority(e.target.value as InvestigationPriority)}
              >
                <option value="P1">P1 — Urgent</option>
                <option value="P2">P2 — High</option>
                <option value="P3">P3 — Standard</option>
                <option value="P4">P4 — Low</option>
              </Select>
            </div>

            <div className="sm:col-span-2 pt-1">
              <Checkbox
                id="inv-open-now"
                checked={openImmediately}
                disabled={submitting}
                onChange={(e) => setOpenImmediately(e.target.checked)}
                label="Open investigation immediately (otherwise saved as Draft)"
              />
            </div>
          </div>
        </Panel>

        <Panel
          title="Victim-Reported Incident Context"
          description="Optional non-PII intake context."
        >
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="inv-victim-ref" className="text-xs font-medium text-bt-text-secondary">
                Victim reference code
              </label>
              <Input
                id="inv-victim-ref"
                monospace
                disabled={submitting}
                value={victimReference}
                onChange={(e) => setVictimReference(e.target.value)}
                placeholder="Internal anonymized reference"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="inv-channel" className="text-xs font-medium text-bt-text-secondary">
                Reporting channel
              </label>
              <Input
                id="inv-channel"
                disabled={submitting}
                value={reportingChannel}
                onChange={(e) => setReportingChannel(e.target.value)}
                placeholder="e.g., Cyber portal, helpline"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="inv-loss" className="text-xs font-medium text-bt-text-secondary">
                Reported financial loss amount
              </label>
              <Input
                id="inv-loss"
                monospace
                disabled={submitting}
                value={reportedLossAmount}
                onChange={(e) => setReportedLossAmount(e.target.value)}
                placeholder="Decimal up to 4 places"
              />
            </div>

            <div className="space-y-1.5">
              <label htmlFor="inv-currency" className="text-xs font-medium text-bt-text-secondary">
                Currency / asset code
              </label>
              <Input
                id="inv-currency"
                monospace
                disabled={submitting}
                value={reportedLossCurrency}
                onChange={(e) => setReportedLossCurrency(e.target.value)}
                placeholder="USD, INR, ETH, BTC"
              />
            </div>

            <div className="space-y-1.5 sm:col-span-2">
              <label
                htmlFor="inv-incident-desc"
                className="text-xs font-medium text-bt-text-secondary"
              >
                Incident narrative
              </label>
              <Textarea
                id="inv-incident-desc"
                disabled={submitting}
                value={incidentDescription}
                onChange={(e) => setIncidentDescription(e.target.value)}
                placeholder="Victim-reported timeline or circumstances (no PII/secrets)."
              />
            </div>
          </div>
        </Panel>

        <div className="flex justify-end gap-3">
          <Link
            href="/investigations"
            className="inline-flex h-9 items-center justify-center rounded-[var(--bt-radius-md)] px-4 text-sm font-medium text-[var(--bt-text-secondary)] hover:bg-[var(--bt-surface-elevated)]"
          >
            Cancel
          </Link>
          <Button type="submit" variant="primary" loading={submitting}>
            Create Investigation
          </Button>
        </div>
      </form>
    </PageContainer>
  );
}

export default function NewInvestigationPage() {
  return (
    <AuthGuard requiredPermission="investigations:write">
      <NewInvestigationForm />
    </AuthGuard>
  );
}
