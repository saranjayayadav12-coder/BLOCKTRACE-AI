"use client";

import {
  Alert,
  Badge,
  Button,
  Card,
  Input,
  LoadingIndicator,
  PageContainer,
} from "@blocktrace/ui";
import { useRouter, useSearchParams } from "next/navigation";
import { Suspense, useEffect, useState, type FormEvent } from "react";
import { useAuth } from "@/components/auth/AuthProvider";
import {
  ApiRequestError,
  fetchApiAvailability,
  type ApiAvailabilityState,
} from "@/lib/api-client";
import { getSafeRedirectPath, validateLoginInput } from "@/lib/auth-helpers";

type LoginApiStatus = "checking" | ApiAvailabilityState;

const API_STATUS_META: Record<
  LoginApiStatus,
  { label: string; tone: "neutral" | "success" | "warning" | "critical" }
> = {
  checking: { label: "Checking API…", tone: "neutral" },
  ready: { label: "API Ready", tone: "success" },
  degraded: { label: "API Degraded", tone: "warning" },
  unavailable: { label: "API Unavailable", tone: "critical" },
};

function LoginForm() {
  const { status, signIn } = useAuth();
  const router = useRouter();
  const searchParams = useSearchParams();
  const redirectTarget = getSafeRedirectPath(searchParams.get("next"));

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [formError, setFormError] = useState<string | null>(null);
  const [apiStatus, setApiStatus] = useState<LoginApiStatus>("checking");

  useEffect(() => {
    if (status === "authenticated") {
      router.replace(redirectTarget);
    }
  }, [status, redirectTarget, router]);

  useEffect(() => {
    const controller = new AbortController();
    let active = true;
    void fetchApiAvailability(controller.signal).then((result) => {
      if (active && !controller.signal.aborted) {
        setApiStatus(result);
      }
    });
    return () => {
      active = false;
      controller.abort();
    };
  }, []);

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
          <Badge tone={API_STATUS_META[apiStatus].tone} className="font-mono">
            {API_STATUS_META[apiStatus].label}
          </Badge>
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
