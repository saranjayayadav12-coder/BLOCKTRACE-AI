import type {
  ApiHealthResponse,
  ApiReadinessResponse,
  AuthSessionResponse,
  CreateInvestigationPayload,
  InvestigationAuditEvent,
  InvestigationDetail,
  InvestigationListResponse,
  InvestigationPriority,
  InvestigationSeverity,
  InvestigationStatus,
  UpdateInvestigationPayload,
  UserSummary,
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
