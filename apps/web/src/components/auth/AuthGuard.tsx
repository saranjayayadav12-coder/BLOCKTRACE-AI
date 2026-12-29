"use client";

import { ErrorState, LoadingIndicator, PageContainer } from "@blocktrace/ui";
import { useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { useAuth } from "@/components/auth/AuthProvider";

/**
 * Client-side route gate paired with backend session enforcement.
 * Backend APIs remain the authoritative authorization boundary.
 */
export function AuthGuard({ children }: { children: ReactNode }) {
  const { status, error, refreshSession } = useAuth();
  const router = useRouter();

  useEffect(() => {
    if (status === "unauthenticated") {
      router.replace("/login");
    }
  }, [status, router]);

  if (status === "loading") {
    return (
      <PageContainer className="flex min-h-screen items-center justify-center">
        <LoadingIndicator label="Verifying investigator session…" />
      </PageContainer>
    );
  }

  if (status === "unavailable") {
    return (
      <PageContainer className="flex min-h-screen items-center justify-center">
        <div className="w-full max-w-lg">
          <ErrorState
            title="Authentication service unavailable"
            description={
              error ??
              "Could not verify your session with the backend API. Protected workspace routes remain locked."
            }
            code="AUTH_SERVICE_UNAVAILABLE"
            onRetry={() => void refreshSession()}
          />
        </div>
      </PageContainer>
    );
  }

  if (status === "unauthenticated") {
    return (
      <PageContainer className="flex min-h-screen items-center justify-center">
        <LoadingIndicator label="Redirecting to sign in…" />
      </PageContainer>
    );
  }

  return <>{children}</>;
}
