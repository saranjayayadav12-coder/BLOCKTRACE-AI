import type {
  ApiHealthResponse,
  ApiReadinessResponse,
  AuthSessionResponse,
  BitcoinAddressInfo,
  BitcoinTransaction,
  ChainNetwork,
  CreateInvestigationPayload,
  EvmAddressInfo,
  EvmTransaction,
  IndicatorType,
  IntakeDetail,
  IntakeEvidenceAttachment,
  IntakeIndicator,
  IntakeListResponse,
  IntakeProcessingEvent,
  IntakeTransaction,
  IntakeWallet,
  InvestigationAuditEvent,
  InvestigationDetail,
  InvestigationListResponse,
  InvestigationPriority,
  InvestigationSeverity,
  InvestigationStatus,
  InvestigationWalletLink,
  LossConfidence,
  NormalizedBlock,
  PaginatedWalletCounterparties,
  PaginatedWalletTimeline,
  PaginatedWalletTransactions,
  PaginatedWalletTransfers,
  ProviderHealthStatus,
  SupportedNetworkInfo,
  UpdateInvestigationPayload,
  UserSummary,
  WalletIndicatorsList,
  WalletProfile,
  WalletRole,
} from "@blocktrace/shared-types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

const CSRF_COOKIE_NAME = "bt_csrf";
const CSRF_HEADER_NAME = "X-CSRF-Token";

export class ApiRequestError extends Error {
  readonly status: number;
  readonly isNetworkError: boolean;

  constructor(message: string, status: number, isNetworkError = false) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
    this.isNetworkError = isNetworkError;
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const encoded = `${encodeURIComponent(name)}=`;
  const parts = document.cookie.split(";");
  for (const raw of parts) {
    const part = raw.trim();
    if (part.startsWith(encoded)) {
      return decodeURIComponent(part.slice(encoded.length));
    }
  }
  return null;
}

async function extractErrorDetail(response: Response, fallback: string): Promise<string> {
  const contentType = response.headers.get("content-type") ?? "";
  if (!contentType.includes("application/json")) {
    return fallback;
  }
  try {
    const data = (await response.json()) as { detail?: unknown };
    if (typeof data.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
  } catch {
    // Empty or malformed JSON body; fall back to generic message.
  }
  return fallback;
}

async function requestJson<T>(
  path: string,
  init: RequestInit,
  fallbackError: string,
): Promise<T> {
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}${path}`, init);
  } catch {
    throw new ApiRequestError(
      "Unable to reach the backend API. Verify the service is running.",
      0,
      true,
    );
  }

  if (!response.ok) {
    const detail = await extractErrorDetail(response, fallbackError);
    throw new ApiRequestError(detail, response.status);
  }

  const text = await response.text();
  if (!text.trim()) {
    throw new ApiRequestError("Unexpected empty response from server.", response.status);
  }
  try {
    return JSON.parse(text) as T;
  } catch {
    throw new ApiRequestError("Unexpected non-JSON response from server.", response.status);
  }
}

export async function fetchApiHealth(): Promise<ApiHealthResponse> {
  return requestJson<ApiHealthResponse>(
    "/health",
    {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
    },
    "API health check failed.",
  );
}

export async function fetchApiReadiness(): Promise<ApiReadinessResponse> {
  return requestJson<ApiReadinessResponse>(
    "/ready",
    {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
    },
    "API readiness check failed.",
  );
}

export async function fetchCurrentSession(): Promise<AuthSessionResponse> {
  return requestJson<AuthSessionResponse>(
    "/api/v1/auth/me",
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Authentication required.",
  );
}

export async function loginRequest(
  email: string,
  password: string,
): Promise<AuthSessionResponse> {
  return requestJson<AuthSessionResponse>(
    "/api/v1/auth/login",
    {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
      },
      credentials: "include",
      body: JSON.stringify({ email, password }),
    },
    "Unable to sign in.",
  );
}

export async function logoutRequest(csrfToken?: string | null): Promise<void> {
  const token = csrfToken ?? readCookie(CSRF_COOKIE_NAME);
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (token) {
    headers[CSRF_HEADER_NAME] = token;
  }
  let response: Response;
  try {
    response = await fetch(`${API_BASE_URL}/api/v1/auth/logout`, {
      method: "POST",
      headers,
      credentials: "include",
    });
  } catch {
    throw new ApiRequestError(
      "Unable to reach the backend API during sign out.",
      0,
      true,
    );
  }
  if (!response.ok && response.status !== 401) {
    const detail = await extractErrorDetail(response, "Sign out failed.");
    throw new ApiRequestError(detail, response.status);
  }
}

function buildCsrfHeaders(withJson = false): Record<string, string> {
  const headers: Record<string, string> = { Accept: "application/json" };
  if (withJson) {
    headers["Content-Type"] = "application/json";
  }
  const token = readCookie(CSRF_COOKIE_NAME);
  if (token) {
    headers[CSRF_HEADER_NAME] = token;
  }
  return headers;
}

export interface InvestigationQueryParams {
  page?: number;
  pageSize?: number;
  search?: string;
  status?: InvestigationStatus | "";
  severity?: InvestigationSeverity | "";
  priority?: InvestigationPriority | "";
  sortBy?: string;
  sortDir?: "asc" | "desc";
}

export async function listInvestigations(
  params: InvestigationQueryParams = {},
): Promise<InvestigationListResponse> {
  const query = new URLSearchParams();
  if (params.page) query.set("page", String(params.page));
  if (params.pageSize) query.set("page_size", String(params.pageSize));
  if (params.search?.trim()) query.set("search", params.search.trim());
  if (params.status) query.set("status", params.status);
  if (params.severity) query.set("severity", params.severity);
  if (params.priority) query.set("priority", params.priority);
  if (params.sortBy) query.set("sort_by", params.sortBy);
  if (params.sortDir) query.set("sort_dir", params.sortDir);

  const qs = query.toString();
  return requestJson<InvestigationListResponse>(
    `/api/v1/investigations${qs ? `?${qs}` : ""}`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to load investigations.",
  );
}

export async function fetchInvestigation(id: string): Promise<InvestigationDetail> {
  return requestJson<InvestigationDetail>(
    `/api/v1/investigations/${encodeURIComponent(id)}`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to load investigation.",
  );
}

export async function createInvestigation(
  payload: CreateInvestigationPayload,
): Promise<InvestigationDetail> {
  return requestJson<InvestigationDetail>(
    "/api/v1/investigations",
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify(payload),
    },
    "Failed to create investigation.",
  );
}

export async function updateInvestigation(
  id: string,
  payload: UpdateInvestigationPayload,
): Promise<InvestigationDetail> {
  return requestJson<InvestigationDetail>(
    `/api/v1/investigations/${encodeURIComponent(id)}`,
    {
      method: "PATCH",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify(payload),
    },
    "Failed to update investigation.",
  );
}

export async function assignInvestigation(
  id: string,
  assignedToId: string | null,
  version?: number,
): Promise<InvestigationDetail> {
  return requestJson<InvestigationDetail>(
    `/api/v1/investigations/${encodeURIComponent(id)}/assign`,
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify({ assigned_to_id: assignedToId, version }),
    },
    "Failed to update assignment.",
  );
}

export async function changeInvestigationStatus(
  id: string,
  status: InvestigationStatus,
  version?: number,
): Promise<InvestigationDetail> {
  return requestJson<InvestigationDetail>(
    `/api/v1/investigations/${encodeURIComponent(id)}/status`,
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify({ status, version }),
    },
    "Failed to update status.",
  );
}

export async function closeInvestigation(
  id: string,
  closureReason: string,
  version?: number,
): Promise<InvestigationDetail> {
  return requestJson<InvestigationDetail>(
    `/api/v1/investigations/${encodeURIComponent(id)}/close`,
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify({ closure_reason: closureReason, version }),
    },
    "Failed to close investigation.",
  );
}

export async function reopenInvestigation(
  id: string,
  version?: number,
): Promise<InvestigationDetail> {
  return requestJson<InvestigationDetail>(
    `/api/v1/investigations/${encodeURIComponent(id)}/reopen`,
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify({ version }),
    },
    "Failed to reopen investigation.",
  );
}

export async function fetchInvestigationAudit(
  id: string,
): Promise<InvestigationAuditEvent[]> {
  return requestJson<InvestigationAuditEvent[]>(
    `/api/v1/investigations/${encodeURIComponent(id)}/audit`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to load audit history.",
  );
}

export async function fetchAssignableUsers(): Promise<UserSummary[]> {
  return requestJson<UserSummary[]>(
    "/api/v1/investigations/assignable-users",
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to load assignable users.",
  );
}

export async function listInvestigationIntakes(
  investigationId: string,
): Promise<IntakeListResponse> {
  const qs = new URLSearchParams({ investigation_id: investigationId, page_size: "50" });
  return requestJson<IntakeListResponse>(
    `/api/v1/intakes?${qs.toString()}`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to load intake submissions.",
  );
}

export async function fetchIntakeDetail(intakeId: string): Promise<IntakeDetail> {
  return requestJson<IntakeDetail>(
    `/api/v1/intakes/${encodeURIComponent(intakeId)}`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to load intake detail.",
  );
}

export async function createIntakeDraft(payload: {
  investigation_id: string;
  incident_description: string;
  reporter_name?: string | null;
  contact_email?: string | null;
  country?: string | null;
  jurisdiction?: string | null;
  fraud_category?: string | null;
  reported_loss_amount?: string | null;
  reported_loss_currency?: string | null;
  loss_confidence: LossConfidence;
}): Promise<IntakeDetail> {
  return requestJson<IntakeDetail>(
    "/api/v1/intakes",
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify(payload),
    },
    "Failed to create intake draft.",
  );
}

export async function transitionIntakeAction(
  intakeId: string,
  action: "submit" | "review" | "accept" | "link",
  version?: number,
): Promise<IntakeDetail> {
  return requestJson<IntakeDetail>(
    `/api/v1/intakes/${encodeURIComponent(intakeId)}/${action}`,
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify({ version }),
    },
    `Failed to ${action} intake submission.`,
  );
}

export async function rejectIntake(
  intakeId: string,
  rejectionReason: string,
  version?: number,
): Promise<IntakeDetail> {
  return requestJson<IntakeDetail>(
    `/api/v1/intakes/${encodeURIComponent(intakeId)}/reject`,
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify({ rejection_reason: rejectionReason, version }),
    },
    "Failed to reject intake submission.",
  );
}

export async function addIntakeWallet(
  intakeId: string,
  payload: {
    network: ChainNetwork;
    reported_address: string;
    wallet_role: WalletRole;
    reported_exchange_name?: string | null;
  },
): Promise<IntakeWallet> {
  return requestJson<IntakeWallet>(
    `/api/v1/intakes/${encodeURIComponent(intakeId)}/wallets`,
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify(payload),
    },
    "Failed to add reported wallet.",
  );
}

export async function addIntakeTransaction(
  intakeId: string,
  payload: {
    network: ChainNetwork;
    reported_tx_hash: string;
    reported_asset_symbol?: string | null;
    reported_amount?: string | null;
    reported_currency?: string | null;
  },
): Promise<IntakeTransaction> {
  return requestJson<IntakeTransaction>(
    `/api/v1/intakes/${encodeURIComponent(intakeId)}/transactions`,
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify(payload),
    },
    "Failed to add reported transaction.",
  );
}

export async function addIntakeIndicator(
  intakeId: string,
  payload: {
    indicator_type: IndicatorType;
    reported_value: string;
    notes?: string | null;
  },
): Promise<IntakeIndicator> {
  return requestJson<IntakeIndicator>(
    `/api/v1/intakes/${encodeURIComponent(intakeId)}/indicators`,
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify(payload),
    },
    "Failed to add indicator.",
  );
}

export async function uploadIntakeEvidence(
  intakeId: string,
  file: File,
): Promise<IntakeEvidenceAttachment> {
  const formData = new FormData();
  formData.append("file", file);
  const token = readCookie(CSRF_COOKIE_NAME);
  const headers: Record<string, string> = { Accept: "application/json" };
  if (token) {
    headers[CSRF_HEADER_NAME] = token;
  }
  return requestJson<IntakeEvidenceAttachment>(
    `/api/v1/intakes/${encodeURIComponent(intakeId)}/evidence`,
    {
      method: "POST",
      headers,
      credentials: "include",
      body: formData,
    },
    "Failed to upload evidence file.",
  );
}

export type ApiAvailabilityState = "ready" | "degraded" | "unavailable";

/**
 * Probes backend readiness using HTTP status only so unauthenticated views
 * never display internal dependency names or connection details.
 */
export async function fetchApiAvailability(
  signal?: AbortSignal,
): Promise<ApiAvailabilityState> {
  try {
    const response = await fetch(`${API_BASE_URL}/ready`, {
      method: "GET",
      headers: { Accept: "application/json" },
      cache: "no-store",
      signal,
    });
    if (response.ok) {
      return "ready";
    }
    if (response.status === 503) {
      return "degraded";
    }
    return "unavailable";
  } catch {
    return "unavailable";
  }
}

export function getEvidenceDownloadUrl(intakeId: string, attachmentId: string): string {
  return `${API_BASE_URL}/api/v1/intakes/${encodeURIComponent(intakeId)}/evidence/${encodeURIComponent(attachmentId)}/download`;
}

export async function fetchIntakeAudit(
  intakeId: string,
): Promise<IntakeProcessingEvent[]> {
  return requestJson<IntakeProcessingEvent[]>(
    `/api/v1/intakes/${encodeURIComponent(intakeId)}/audit`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to load intake audit history.",
  );
}

export async function fetchSupportedNetworks(): Promise<SupportedNetworkInfo[]> {
  return requestJson<SupportedNetworkInfo[]>(
    "/api/v1/blockchain/networks",
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to load supported blockchain networks.",
  );
}

export async function fetchProviderHealth(): Promise<ProviderHealthStatus[]> {
  return requestJson<ProviderHealthStatus[]>(
    "/api/v1/blockchain/providers/health",
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to check blockchain provider health.",
  );
}

export async function fetchLatestBlock(network: ChainNetwork): Promise<NormalizedBlock> {
  return requestJson<NormalizedBlock>(
    `/api/v1/blockchain/${encodeURIComponent(network)}/blocks/latest`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to retrieve latest block.",
  );
}

export async function fetchAddressInfo(
  network: ChainNetwork,
  address: string,
): Promise<BitcoinAddressInfo | EvmAddressInfo> {
  return requestJson<BitcoinAddressInfo | EvmAddressInfo>(
    `/api/v1/blockchain/${encodeURIComponent(network)}/addresses/${encodeURIComponent(address)}`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to retrieve address information.",
  );
}

export async function fetchTransactionInfo(
  network: ChainNetwork,
  txHash: string,
): Promise<BitcoinTransaction | EvmTransaction> {
  return requestJson<BitcoinTransaction | EvmTransaction>(
    `/api/v1/blockchain/${encodeURIComponent(network)}/transactions/${encodeURIComponent(txHash)}`,
    {
      method: "GET",
      headers: { Accept: "application/json" },
      credentials: "include",
      cache: "no-store",
    },
    "Failed to retrieve transaction information.",
  );
}

export async function fetchWalletProfile(
  network: ChainNetwork,
  address: string,
  refresh = false,
): Promise<WalletProfile> {
  const qs = refresh ? "?refresh=true" : "";
  return requestJson<WalletProfile>(
    `/api/v1/intelligence/wallets/${encodeURIComponent(network)}/${encodeURIComponent(address)}${qs}`,
    { method: "GET", headers: { Accept: "application/json" }, credentials: "include", cache: "no-store" },
    "Failed to retrieve wallet profile.",
  );
}

export async function fetchWalletTransactions(
  network: ChainNetwork,
  address: string,
  limit = 25,
  offset = 0,
): Promise<PaginatedWalletTransactions> {
  return requestJson<PaginatedWalletTransactions>(
    `/api/v1/intelligence/wallets/${encodeURIComponent(network)}/${encodeURIComponent(address)}/transactions?limit=${limit}&offset=${offset}`,
    { method: "GET", headers: { Accept: "application/json" }, credentials: "include", cache: "no-store" },
    "Failed to retrieve wallet transactions.",
  );
}

export async function fetchWalletTransfers(
  network: ChainNetwork,
  address: string,
  limit = 25,
  offset = 0,
): Promise<PaginatedWalletTransfers> {
  return requestJson<PaginatedWalletTransfers>(
    `/api/v1/intelligence/wallets/${encodeURIComponent(network)}/${encodeURIComponent(address)}/transfers?limit=${limit}&offset=${offset}`,
    { method: "GET", headers: { Accept: "application/json" }, credentials: "include", cache: "no-store" },
    "Failed to retrieve token transfers.",
  );
}

export async function fetchWalletCounterparties(
  network: ChainNetwork,
  address: string,
  limit = 25,
  offset = 0,
): Promise<PaginatedWalletCounterparties> {
  return requestJson<PaginatedWalletCounterparties>(
    `/api/v1/intelligence/wallets/${encodeURIComponent(network)}/${encodeURIComponent(address)}/counterparties?limit=${limit}&offset=${offset}`,
    { method: "GET", headers: { Accept: "application/json" }, credentials: "include", cache: "no-store" },
    "Failed to retrieve wallet counterparties.",
  );
}

export async function fetchWalletTimeline(
  network: ChainNetwork,
  address: string,
  limit = 25,
  offset = 0,
): Promise<PaginatedWalletTimeline> {
  return requestJson<PaginatedWalletTimeline>(
    `/api/v1/intelligence/wallets/${encodeURIComponent(network)}/${encodeURIComponent(address)}/timeline?limit=${limit}&offset=${offset}`,
    { method: "GET", headers: { Accept: "application/json" }, credentials: "include", cache: "no-store" },
    "Failed to retrieve wallet timeline.",
  );
}

export async function fetchWalletIndicators(
  network: ChainNetwork,
  address: string,
): Promise<WalletIndicatorsList> {
  return requestJson<WalletIndicatorsList>(
    `/api/v1/intelligence/wallets/${encodeURIComponent(network)}/${encodeURIComponent(address)}/indicators`,
    { method: "GET", headers: { Accept: "application/json" }, credentials: "include", cache: "no-store" },
    "Failed to retrieve wallet indicators.",
  );
}

export async function fetchInvestigationWallets(
  investigationId: string,
): Promise<InvestigationWalletLink[]> {
  return requestJson<InvestigationWalletLink[]>(
    `/api/v1/investigations/${encodeURIComponent(investigationId)}/wallets`,
    { method: "GET", headers: { Accept: "application/json" }, credentials: "include", cache: "no-store" },
    "Failed to retrieve linked wallets.",
  );
}

export async function linkWalletToInvestigation(
  investigationId: string,
  payload: {
    network: ChainNetwork;
    address: string;
    intake_id?: string | null;
    role_label?: string;
    notes?: string;
  },
): Promise<InvestigationWalletLink> {
  return requestJson<InvestigationWalletLink>(
    `/api/v1/investigations/${encodeURIComponent(investigationId)}/wallets`,
    {
      method: "POST",
      headers: buildCsrfHeaders(true),
      credentials: "include",
      body: JSON.stringify(payload),
    },
    "Failed to link wallet to investigation.",
  );
}
