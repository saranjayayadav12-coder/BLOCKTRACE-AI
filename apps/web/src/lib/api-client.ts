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
