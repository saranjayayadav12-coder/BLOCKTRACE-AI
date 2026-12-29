"use client";

import type { AuthSessionResponse, UserPublic } from "@blocktrace/shared-types";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";
import {
  ApiRequestError,
  fetchCurrentSession,
  loginRequest,
  logoutRequest,
} from "@/lib/api-client";

export type AuthStatus =
  | "loading"
  | "authenticated"
  | "unauthenticated"
  | "unavailable";

interface AuthContextValue {
  status: AuthStatus;
  user: UserPublic | null;
  permissions: string[];
  error: string | null;
  refreshSession: () => Promise<void>;
  signIn: (email: string, password: string) => Promise<AuthSessionResponse>;
  signOut: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const [status, setStatus] = useState<AuthStatus>("loading");
  const [user, setUser] = useState<UserPublic | null>(null);
  const [permissions, setPermissions] = useState<string[]>([]);
  const [csrfToken, setCsrfToken] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const refreshSession = useCallback(async () => {
    setStatus("loading");
    setError(null);
    try {
      const session = await fetchCurrentSession();
      setUser(session.user);
      setPermissions(session.permissions);
      setCsrfToken(session.csrf_token);
      setStatus("authenticated");
    } catch (err) {
      setUser(null);
      setPermissions([]);
      setCsrfToken(null);
      if (err instanceof ApiRequestError && err.status === 401) {
        setStatus("unauthenticated");
      } else {
        setError(
          err instanceof Error
            ? err.message
            : "Authentication service is currently unreachable.",
        );
        setStatus("unavailable");
      }
    }
  }, []);

  useEffect(() => {
    void refreshSession();
  }, [refreshSession]);

  const signIn = useCallback(async (email: string, password: string) => {
    const session = await loginRequest(email, password);
    setUser(session.user);
    setPermissions(session.permissions);
    setCsrfToken(session.csrf_token);
    setError(null);
    setStatus("authenticated");
    return session;
  }, []);

  const signOut = useCallback(async () => {
    try {
      await logoutRequest(csrfToken);
    } finally {
      setUser(null);
      setPermissions([]);
      setCsrfToken(null);
      setStatus("unauthenticated");
    }
  }, [csrfToken]);

  const value = useMemo<AuthContextValue>(
    () => ({
      status,
      user,
      permissions,
      error,
      refreshSession,
      signIn,
      signOut,
    }),
    [status, user, permissions, error, refreshSession, signIn, signOut],
  );

  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;
}

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) {
    throw new Error("useAuth must be used inside an AuthProvider.");
  }
  return ctx;
}
