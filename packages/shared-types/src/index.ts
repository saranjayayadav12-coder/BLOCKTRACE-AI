/**
 * Provenance classification required on all blockchain, analytics, and AI outputs.
 * Mirrors apps/api/app/core/provenance.py.
 */
export type ProvenanceStatus =
  | "LIVE"
  | "VERIFIED"
  | "INFERRED"
  | "DEMONSTRATION"
  | "UNAVAILABLE";

/**
 * Target blockchain networks defined for SIH26183.
 * Declaration here does NOT imply active provider integration.
 */
export type ChainNetwork =
  | "ethereum"
  | "bitcoin"
  | "polygon"
  | "bsc"
  | "arbitrum";

export type ChainModel = "EVM_ACCOUNT" | "BITCOIN_UTXO";

export interface DependencyCheck {
  status: "ok" | "disabled" | "unconfigured" | "unavailable";
  required: boolean;
  detail: string;
}

export interface ApiHealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface ApiReadinessResponse {
  status: "ready" | "not_ready";
  service: string;
  dependencies: Record<string, DependencyCheck>;
  timestamp: string;
}

export type UserRole = "ADMIN" | "INVESTIGATOR" | "ANALYST" | "VIEWER";

export type AccountStatus = "ACTIVE" | "DISABLED" | "LOCKED";

export interface UserPublic {
  id: string;
  email: string;
  display_name: string;
  role: UserRole;
  status: AccountStatus;
  created_at: string;
  last_login_at: string | null;
}

export interface AuthSessionResponse {
  user: UserPublic;
  permissions: string[];
  csrf_token: string | null;
}

export type InvestigationStatus =
  | "DRAFT"
  | "OPEN"
  | "UNDER_INVESTIGATION"
  | "ON_HOLD"
  | "CLOSED";

export type InvestigationSeverity = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export type InvestigationPriority = "P1" | "P2" | "P3" | "P4";

export type InvestigationEventType =
  | "CREATED"
  | "UPDATED"
  | "ASSIGNED"
  | "STATUS_CHANGED"
  | "CLOSED"
  | "REOPENED";

export interface UserSummary {
  id: string;
  display_name: string;
  email: string;
  role: string;
}

export interface EvidenceSummary {
  evidence_count: number | null;
  wallet_count: number | null;
  transaction_count: number | null;
}

export interface InvestigationListItem {
  id: string;
  reference_id: string;
  title: string;
  category: string;
  severity: InvestigationSeverity;
  priority: InvestigationPriority;
  status: InvestigationStatus;
  created_by: UserSummary;
  assigned_to: UserSummary | null;
  reported_loss_amount: string | null;
  reported_loss_currency: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface InvestigationListResponse {
  items: InvestigationListItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface InvestigationDetail {
  id: string;
  reference_id: string;
  title: string;
  description: string;
  category: string;
  fraud_typology: string | null;
  severity: InvestigationSeverity;
  priority: InvestigationPriority;
  status: InvestigationStatus;
  created_by: UserSummary;
  assigned_to: UserSummary | null;
  opened_at: string | null;
  closed_at: string | null;
  closure_reason: string | null;
  victim_reference: string | null;
  incident_date: string | null;
  incident_description: string | null;
  reported_loss_amount: string | null;
  reported_loss_currency: string | null;
  reporting_channel: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  allowed_next_statuses: InvestigationStatus[];
  evidence_summary: EvidenceSummary;
}

export interface CreateInvestigationPayload {
  title: string;
  description: string;
  category: string;
  fraud_typology?: string | null;
  severity: InvestigationSeverity;
  priority: InvestigationPriority;
  open_immediately: boolean;
  victim_reference?: string | null;
  incident_date?: string | null;
  incident_description?: string | null;
  reported_loss_amount?: string | null;
  reported_loss_currency?: string | null;
  reporting_channel?: string | null;
}

export interface UpdateInvestigationPayload {
  version: number;
  title?: string;
  description?: string;
  category?: string;
  fraud_typology?: string | null;
  severity?: InvestigationSeverity;
  priority?: InvestigationPriority;
  victim_reference?: string | null;
  incident_description?: string | null;
  reported_loss_amount?: string | null;
  reported_loss_currency?: string | null;
  reporting_channel?: string | null;
}

export interface InvestigationAuditEvent {
  id: string;
  investigation_id: string;
  actor: UserSummary | null;
  event_type: InvestigationEventType;
  metadata_json: Record<string, unknown>;
  created_at: string;
}
