import type {
  InvestigationPriority,
  InvestigationSeverity,
  InvestigationStatus,
} from "@blocktrace/shared-types";

export const STATUS_LABELS: Record<InvestigationStatus, string> = {
  DRAFT: "Draft",
  OPEN: "Open",
  UNDER_INVESTIGATION: "Under Investigation",
  ON_HOLD: "On Hold",
  CLOSED: "Closed",
};

export const STATUS_BADGE_TONE: Record<
  InvestigationStatus,
  "neutral" | "accent" | "success" | "warning" | "critical" | "info"
> = {
  DRAFT: "neutral",
  OPEN: "info",
  UNDER_INVESTIGATION: "accent",
  ON_HOLD: "warning",
  CLOSED: "success",
};

export const SEVERITY_BADGE_TONE: Record<
  InvestigationSeverity,
  "neutral" | "accent" | "success" | "warning" | "critical" | "info"
> = {
  LOW: "neutral",
  MEDIUM: "info",
  HIGH: "warning",
  CRITICAL: "critical",
};

export const PRIORITY_LABELS: Record<InvestigationPriority, string> = {
  P1: "P1 — Urgent",
  P2: "P2 — High",
  P3: "P3 — Standard",
  P4: "P4 — Low",
};

export function validateCreateInvestigationInput(input: {
  title: string;
  description: string;
  category: string;
  reportedLossAmount: string;
  reportedLossCurrency: string;
}): string | null {
  if (input.title.trim().length < 3) {
    return "Title must be at least 3 characters.";
  }
  if (input.description.trim().length < 5) {
    return "Description must be at least 5 characters.";
  }
  if (input.category.trim().length < 2) {
    return "Category must be at least 2 characters.";
  }
  const amount = input.reportedLossAmount.trim();
  const currency = input.reportedLossCurrency.trim();
  if (amount) {
    if (!/^\d+(\.\d{1,4})?$/.test(amount)) {
      return "Reported loss amount must be a non-negative decimal with up to 4 decimal places.";
    }
    if (!currency) {
      return "Currency code is required when a reported loss amount is entered.";
    }
  }
  return null;
}

export function formatLossAmount(
  amount: string | null,
  currency: string | null,
): string | null {
  if (!amount) {
    return null;
  }
  return currency ? `${amount} ${currency}` : amount;
}
