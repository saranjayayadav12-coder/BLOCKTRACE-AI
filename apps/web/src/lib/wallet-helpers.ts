import type {
  ChainNetwork,
  InvestigationWalletLink,
  ProvenanceStatus,
} from "@blocktrace/shared-types";

export const SUPPORTED_WALLET_NETWORKS: readonly { value: ChainNetwork; label: string }[] = [
  { value: "bitcoin", label: "Bitcoin (BTC · UTXO)" },
  { value: "ethereum", label: "Ethereum (ETH · Chain 1)" },
  { value: "polygon", label: "Polygon (POL · Chain 137)" },
  { value: "bsc", label: "BNB Smart Chain (BNB · Chain 56)" },
  { value: "arbitrum", label: "Arbitrum One (ETH · Chain 42161)" },
];

const EVM_ADDRESS_RE = /^0x[0-9a-fA-F]{40}$/;
const BTC_LEGACY_RE = /^[13][a-km-zA-HJ-NP-Z1-9]{25,34}$/;
const BTC_BECH32_RE = /^bc1[ac-hj-np-z02-9]{11,71}$/;

export function validateWalletLinkInput(
  network: ChainNetwork,
  rawAddress: string,
): { valid: boolean; normalized: string; error: string | null } {
  const addr = rawAddress.trim();
  if (!addr) {
    return { valid: false, normalized: "", error: "Wallet address is required." };
  }
  if (network === "bitcoin") {
    if (!BTC_LEGACY_RE.test(addr) && !BTC_BECH32_RE.test(addr)) {
      return {
        valid: false,
        normalized: addr,
        error: "Enter a valid Bitcoin mainnet address (Base58 or bc1 Bech32).",
      };
    }
    return { valid: true, normalized: addr, error: null };
  }
  if (!EVM_ADDRESS_RE.test(addr)) {
    return {
      valid: false,
      normalized: addr,
      error: `Enter a valid ${network} address (0x followed by 40 hexadecimal characters).`,
    };
  }
  return { valid: true, normalized: addr, error: null };
}

export function isWalletAlreadyLinked(
  linked: Pick<InvestigationWalletLink, "wallet">[],
  network: ChainNetwork,
  rawAddress: string,
): boolean {
  const trimmed = rawAddress.trim();
  const target = network === "bitcoin" ? trimmed : trimmed.toLowerCase();
  return linked.some((item) => {
    if (item.wallet.network !== network) return false;
    const existing =
      network === "bitcoin"
        ? item.wallet.address_original
        : item.wallet.address_normalized.toLowerCase();
    return existing === target;
  });
}

export function buildWalletWorkspaceHref(network: ChainNetwork, address: string): string {
  return `/explorer/${encodeURIComponent(network)}/${encodeURIComponent(address)}`;
}

export function buildLinkWalletPayload(input: {
  network: ChainNetwork;
  address: string;
  intakeId?: string | null;
  roleLabel?: string;
  notes?: string;
}): {
  network: ChainNetwork;
  address: string;
  intake_id?: string | null;
  role_label: string;
  notes?: string;
} {
  const payload: {
    network: ChainNetwork;
    address: string;
    intake_id?: string | null;
    role_label: string;
    notes?: string;
  } = {
    network: input.network,
    address: input.address.trim(),
    role_label: (input.roleLabel?.trim() || "REPORTED_WALLET").toUpperCase(),
  };
  if (input.intakeId && input.intakeId.trim()) {
    payload.intake_id = input.intakeId.trim();
  }
  if (input.notes && input.notes.trim()) {
    payload.notes = input.notes.trim();
  }
  return payload;
}

export function formatWalletLinkError(status: number, message: string): string {
  if (status === 403) {
    return "Permission denied: you do not have access to link wallets to this investigation.";
  }
  if (status === 401) {
    return "Session expired. Please sign in again.";
  }
  return message || "Unable to link wallet to investigation.";
}

export type LinkedWalletKpiSource = {
  wallet: {
    provenance_status?: ProvenanceStatus | string | null;
    balance_status?: string | null;
    history_complete?: boolean;
  };
};

export interface LinkedWalletsKpiSummary {
  count: number;
  provenanceStatus: ProvenanceStatus | null;
  supportingText: string;
}

const KNOWN_PROVENANCE = new Set<ProvenanceStatus>([
  "LIVE",
  "VERIFIED",
  "INFERRED",
  "DEMONSTRATION",
  "UNAVAILABLE",
]);

/**
 * Derive the Linked Wallets KPI provenance strictly from persisted wallet rows.
 * Never hardcodes LIVE or VERIFIED, and never derives provenance from wallet count alone.
 */
export function deriveLinkedWalletsKpi(
  linked: LinkedWalletKpiSource[],
  state: { loading?: boolean; error?: string | null } = {},
): LinkedWalletsKpiSummary {
  if (state.error) {
    return {
      count: linked.length,
      provenanceStatus: "UNAVAILABLE",
      supportingText: "Wallet lookup unavailable",
    };
  }
  if (state.loading) {
    return {
      count: linked.length,
      provenanceStatus: null,
      supportingText: "Loading linked wallets…",
    };
  }
  if (linked.length === 0) {
    return {
      count: 0,
      provenanceStatus: null,
      supportingText: "No wallets linked yet",
    };
  }

  let liveCount = 0;
  let verifiedCount = 0;
  let unavailableCount = 0;
  let otherCount = 0;
  let partialHistoryCount = 0;

  for (const item of linked) {
    const rawStatus = item.wallet?.provenance_status;
    const status =
      typeof rawStatus === "string" && KNOWN_PROVENANCE.has(rawStatus as ProvenanceStatus)
        ? (rawStatus as ProvenanceStatus)
        : "UNAVAILABLE";

    if (status === "LIVE") {
      liveCount += 1;
    } else if (status === "VERIFIED") {
      verifiedCount += 1;
    } else if (status === "UNAVAILABLE") {
      unavailableCount += 1;
    } else {
      otherCount += 1;
    }

    if (item.wallet?.history_complete === false) {
      partialHistoryCount += 1;
    }
  }

  const total = linked.length;
  const partialSuffix =
    partialHistoryCount > 0 ? ` · ${partialHistoryCount} partial history` : "";

  if (verifiedCount === total) {
    return {
      count: total,
      provenanceStatus: "VERIFIED",
      supportingText: `${verifiedCount} verified${partialSuffix}`,
    };
  }
  if (liveCount + verifiedCount === total) {
    return {
      count: total,
      provenanceStatus: "LIVE",
      supportingText:
        verifiedCount > 0
          ? `${liveCount} live, ${verifiedCount} verified${partialSuffix}`
          : `${liveCount} synced from provider${partialSuffix}`,
    };
  }
  if (unavailableCount === total) {
    return {
      count: total,
      provenanceStatus: "UNAVAILABLE",
      supportingText: `${unavailableCount} unavailable`,
    };
  }
  if (unavailableCount > 0) {
    const synced = liveCount + verifiedCount;
    return {
      count: total,
      provenanceStatus: "UNAVAILABLE",
      supportingText:
        synced > 0
          ? `${synced} live, ${unavailableCount} unavailable${partialSuffix}`
          : `${unavailableCount} unavailable, ${otherCount} other`,
    };
  }
  return {
    count: total,
    provenanceStatus: "INFERRED",
    supportingText: `${total} linked (${otherCount} non-live)${partialSuffix}`,
  };
}
