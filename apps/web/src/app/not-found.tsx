import { EmptyState, PageContainer } from "@blocktrace/ui";
import Link from "next/link";

export default function NotFound() {
  return (
    <PageContainer className="flex min-h-[70vh] items-center justify-center">
      <div className="w-full max-w-lg space-y-4">
        <EmptyState
          title="404 — Route not found"
          description="The requested BLOCKTRACE AI workspace route does not exist."
          action={
            <Link
              href="/dashboard"
              className="inline-flex h-9 items-center justify-center rounded-[var(--bt-radius-md)] bg-[var(--bt-accent-primary)] px-4 text-sm font-medium text-[var(--bt-text-inverse)] transition-colors hover:bg-[var(--bt-accent-primary-hover)]"
            >
              Return to Command Center
            </Link>
          }
        />
      </div>
    </PageContainer>
  );
}
