/**
 * Pure frontend authentication helpers (strictly zero browser-storage tokens).
 */

export const DEFAULT_POST_LOGIN_PATH = "/dashboard";

/**
 * Validate a `?next=` redirect target to prevent open redirects and /login loops.
 * Only allows single-slash relative internal workspace paths.
 */
export function getSafeRedirectPath(rawNext: string | null | undefined): string {
  if (!rawNext) {
    return DEFAULT_POST_LOGIN_PATH;
  }
  const trimmed = rawNext.trim();
  if (!trimmed.startsWith("/") || trimmed.startsWith("//") || trimmed.includes("\\")) {
    return DEFAULT_POST_LOGIN_PATH;
  }
  // Reject scheme-like values or control characters
  if (/[\r\n]/.test(trimmed) || /^\/[a-zA-Z][a-zA-Z0-9+.-]*:/.test(trimmed)) {
    return DEFAULT_POST_LOGIN_PATH;
  }
  // Prevent redirect loop back into /login
  if (trimmed === "/login" || trimmed.startsWith("/login?") || trimmed.startsWith("/login/")) {
    return DEFAULT_POST_LOGIN_PATH;
  }
  return trimmed;
}

/**
 * Check whether the current user's server-provided permission list includes a permission.
 * Note: UI visibility only — backend APIs remain the authoritative enforcement layer.
 */
export function hasClientPermission(permissions: readonly string[], required: string): boolean {
  return permissions.includes(required);
}

/**
 * Basic client-side login input validation before sending a request.
 */
export function validateLoginInput(email: string, password: string): string | null {
  const normalizedEmail = email.trim();
  if (!normalizedEmail || !normalizedEmail.includes("@")) {
    return "Enter a valid email address.";
  }
  if (!password) {
    return "Enter your password.";
  }
  return null;
}
