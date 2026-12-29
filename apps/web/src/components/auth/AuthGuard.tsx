"use client";

import { ErrorState, LoadingIndicator, PageContainer } from "@blocktrace/ui";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, type ReactNode } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import { getSafeRedirectPath, hasClientPermission } from "@/lib/auth-helpers";

interface AuthGuardProps {
  children: ReactNode;
  requiredPermission?: string;
}

/**
 * Client-side route gate paired with backend session & RBAC enforcement.
 * Backend APIs remain the authoritative authorization boundary.
 */
export function AuthGuard({ children, requiredPermission }: AuthGuardProps) {
  const { status, permissions, error, refreshSession } = useAuth();
  const router = useRouter();
  const pathname = usePathname() ?? "/dashboard";

  useEffect(() => {
    if (status === "unauthenticated") {
      const target = getSafeRedirectPath(pathname);
      router.replace(`/login?next=${encodeURIComponent(target)}`);
    }
  }, [status, pathname, router]);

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

  if (requiredPermission && !hasClientPermission(permissions, requiredPermission)) {
    return (
      <PageContainer className="flex min-h-[60vh] items-center justify-center">
        <div className="w-full max-w-lg">
          <ErrorState
            title="403 — Access restricted"
            description="Your current account role does not have permission to access this workspace. Backend endpoints independently enforce this restriction."
            code="FORBIDDEN"
          />
        </div>
      </PageContainer>
    );
  }

  return <>{children}</>;
}
