/**
 * Provenance classification required on all blockchain, analytics, and AI outputs.
 * Mirrors apps/api/app/core/provenance.py.
 */
export type ProvenanceStatus =
  | "LIVE"
  | "VERIFIED"
  | "INFERRED"
  | "DEMONSTRATION"
  | "UNAVAILABLE";

/**
 * Target blockchain networks defined for SIH26183.
 * Declaration here does NOT imply active provider integration.
 */
export type ChainNetwork =
  | "ethereum"
  | "bitcoin"
  | "polygon"
  | "bsc"
  | "arbitrum";

export type ChainModel = "EVM_ACCOUNT" | "BITCOIN_UTXO";

export interface DependencyCheck {
  status: "ok" | "disabled" | "unconfigured" | "unavailable";
  required: boolean;
  detail: string;
}

export interface ApiHealthResponse {
  status: "ok";
  service: string;
  version: string;
  environment: string;
  timestamp: string;
}

export interface ApiReadinessResponse {
  status: "ready" | "not_ready";
  service: string;
  dependencies: Record<string, DependencyCheck>;
  timestamp: string;
}

export type UserRole = "ADMIN" | "INVESTIGATOR" | "ANALYST" | "VIEWER";

export type AccountStatus = "ACTIVE" | "DISABLED" | "LOCKED";

export interface UserPublic {
  id: string;
  email: string;
  display_name: string;
  role: UserRole;
  status: AccountStatus;
  created_at: string;
  last_login_at: string | null;
}

export interface AuthSessionResponse {
  user: UserPublic;
  permissions: string[];
  csrf_token: string | null;
}
