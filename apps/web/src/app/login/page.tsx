"use client";

import {
  Alert,
  Badge,
  Button,
  Card,
  Input,
  LoadingIndicator,
  PageContainer,
  ProvenanceBadge,
} from "@blocktrace/ui";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import { ApiRequestError } from "@/lib/api-client";
import { getSafeRedirectPath, validateLoginInput } from "@/lib/auth-helpers";

function LoginForm() {
  const { status, signIn } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectTarget = getSafeRedirectPath(searchParams.get("next"));

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);

  useEffect(() => {
    if (status === "authenticated") {
      router.replace(redirectTarget);
    }
  }, [status, redirectTarget, router]);

  const handleSubmit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    const validationError = validateLoginInput(email, password);
    if (validationError) {
      setFormError(validationError);
      return;
    }

    setFormError(null);
    setSubmitting(true);
    try {
      await signIn(email.trim(), password);
      router.replace(redirectTarget);
    } catch (err) {
      if (err instanceof ApiRequestError) {
        setFormError(err.message);
      } else {
        setFormError("Unable to reach authentication service. Verify the backend API is running.");
      }
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <Card className="w-full max-w-md space-y-6 p-6 sm:p-8">
      <div className="space-y-2">
        <div className="flex flex-wrap items-center gap-2">
          <Badge tone="accent" className="font-mono">
            BLOCKTRACE AI
          </Badge>
          <ProvenanceBadge status="UNAVAILABLE" />
        </div>
        <h1 className="text-2xl font-semibold tracking-tight text-bt-text-primary">
          Investigator Sign In
        </h1>
        <p className="text-xs leading-relaxed text-bt-text-secondary">
          Access requires an administrator-provisioned investigator account.
          Sessions are stored server-side via HTTP-only cookies.
        </p>
      </div>

      {formError ? (
        <Alert tone="critical" title="Sign in failed" description={formError} />
      ) : null}

      <form onSubmit={(e) => void handleSubmit(e)} noValidate className="space-y-4">
        <div className="space-y-1.5">
          <label
            htmlFor="login-email"
            className="block text-xs font-medium text-bt-text-secondary"
          >
            Email address
          </label>
          <Input
            id="login-email"
            name="email"
            type="email"
            autoComplete="email"
            required
            disabled={submitting}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            placeholder="investigator@agency.example"
          />
        </div>

        <div className="space-y-1.5">
          <label
            htmlFor="login-password"
            className="block text-xs font-medium text-bt-text-secondary"
          >
            Password
          </label>
          <Input
            id="login-password"
            name="password"
            type="password"
            autoComplete="current-password"
            required
            disabled={submitting}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="Enter password"
          />
        </div>

        <Button type="submit" variant="primary" className="w-full" loading={submitting}>
          Sign In
        </Button>
      </form>

      <p className="border-t border-[var(--bt-border-subtle)] pt-4 text-[11px] leading-relaxed text-bt-text-muted">
        Public registration is disabled. Never submit cryptocurrency private
        keys or seed phrases.
      </p>
    </Card>
  );
}

export default function LoginPage() {
  return (
    <PageContainer className="flex min-h-screen items-center justify-center">
      <Suspense fallback={<LoadingIndicator label="Loading sign in…" />}>
        <LoginForm />
      </Suspense>
    </PageContainer>
  );
}
