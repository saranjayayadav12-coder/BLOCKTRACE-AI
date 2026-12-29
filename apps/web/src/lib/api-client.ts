import type {
  ApiHealthResponse,
  ApiReadinessResponse,
  AuthSessionResponse,
} from "@blocktrace/shared-types";

const API_BASE_URL =
  process.env.NEXT_PUBLIC_API_BASE_URL ?? "http://localhost:8000";

const CSRF_COOKIE_NAME = "bt_csrf";
const CSRF_HEADER_NAME = "X-CSRF-Token";

export class ApiRequestError extends Error {
  readonly status: number;

  constructor(message: string, status: number) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
  }
}

function readCookie(name: string): string | null {
  if (typeof document === "undefined") {
    return null;
  }
  const encoded = encodeURIComponent(name) + "=";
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
  try {
    const data = (await response.json()) as { detail?: unknown };
    if (typeof data.detail === "string" && data.detail.trim()) {
      return data.detail;
    }
  } catch {
    // Non-JSON error body; fall back to generic message.
  }
  return fallback;
}

export async function fetchApiHealth(): Promise<ApiHealthResponse> {
  const response = await fetch(`${API_BASE_URL}/health`, {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new ApiRequestError(
      `API health check failed with status ${response.status}`,
      response.status,
    );
  }
  return (await response.json()) as ApiHealthResponse;
}

export async function fetchApiReadiness(): Promise<ApiReadinessResponse> {
  const response = await fetch(`${API_BASE_URL}/ready`, {
    method: "GET",
    headers: { Accept: "application/json" },
    cache: "no-store",
  });
  if (!response.ok) {
    throw new ApiRequestError(
      `API readiness check failed with status ${response.status}`,
      response.status,
    );
  }
  return (await response.json()) as ApiReadinessResponse;
}

export async function fetchCurrentSession(): Promise<AuthSessionResponse> {
  const response = await fetch(`${API_BASE_URL}/api/v1/auth/me`, {
    method: "GET",
    headers: { Accept: "application/json" },
    credentials: "include",
    cache: "no-store",
  });
  if (!response.ok) {
    const detail = await extractErrorDetail(response, "Authentication required.");
    throw new ApiRequestError(detail, response.status);
  }
  return (await response.json()) as AuthSessionResponse;
}

export async function loginRequest(
  email: string,
  password: string,
): Promise<AuthSessionResponse> {
  const response = await fetch(`${API_BASE_URL}/api/v1/auth/login`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "application/json",
    },
    credentials: "include",
    body: JSON.stringify({ email, password }),
  });
  if (!response.ok) {
    const detail = await extractErrorDetail(response, "Unable to sign in.");
    throw new ApiRequestError(detail, response.status);
  }
  return (await response.json()) as AuthSessionResponse;
}

export async function logoutRequest(csrfToken?: string | null): Promise<void> {
  const token = csrfToken ?? readCookie(CSRF_COOKIE_NAME);
  const headers: Record<string, string> = {
    Accept: "application/json",
  };
  if (token) {
    headers[CSRF_HEADER_NAME] = token;
  }
  const response = await fetch(`${API_BASE_URL}/api/v1/auth/logout`, {
    method: "POST",
    headers,
    credentials: "include",
  });
  if (!response.ok && response.status !== 401) {
    const detail = await extractErrorDetail(response, "Sign out failed.");
    throw new ApiRequestError(detail, response.status);
  }
}
