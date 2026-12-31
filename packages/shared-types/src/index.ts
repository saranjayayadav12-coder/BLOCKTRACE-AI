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

export type InvestigationStatus =
  | "DRAFT"
  | "OPEN"
  | "UNDER_INVESTIGATION"
  | "ON_HOLD"
  | "CLOSED";

export type InvestigationSeverity = "LOW" | "MEDIUM" | "HIGH" | "CRITICAL";

export type InvestigationPriority = "P1" | "P2" | "P3" | "P4";

export type InvestigationEventType =
  | "CREATED"
  | "UPDATED"
  | "ASSIGNED"
  | "STATUS_CHANGED"
  | "CLOSED"
  | "REOPENED";

export interface UserSummary {
  id: string;
  display_name: string;
  email: string;
  role: string;
}

export interface EvidenceSummary {
  evidence_count: number | null;
  wallet_count: number | null;
  transaction_count: number | null;
}

export interface InvestigationListItem {
  id: string;
  reference_id: string;
  title: string;
  category: string;
  severity: InvestigationSeverity;
  priority: InvestigationPriority;
  status: InvestigationStatus;
  created_by: UserSummary;
  assigned_to: UserSummary | null;
  reported_loss_amount: string | null;
  reported_loss_currency: string | null;
  version: number;
  created_at: string;
  updated_at: string;
}

export interface InvestigationListResponse {
  items: InvestigationListItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface InvestigationDetail {
  id: string;
  reference_id: string;
  title: string;
  description: string;
  category: string;
  fraud_typology: string | null;
  severity: InvestigationSeverity;
  priority: InvestigationPriority;
  status: InvestigationStatus;
  created_by: UserSummary;
  assigned_to: UserSummary | null;
  opened_at: string | null;
  closed_at: string | null;
  closure_reason: string | null;
  victim_reference: string | null;
  incident_date: string | null;
  incident_description: string | null;
  reported_loss_amount: string | null;
  reported_loss_currency: string | null;
  reporting_channel: string | null;
  version: number;
  created_at: string;
  updated_at: string;
  allowed_next_statuses: InvestigationStatus[];
  evidence_summary: EvidenceSummary;
}

export interface CreateInvestigationPayload {
  title: string;
  description: string;
  category: string;
  fraud_typology?: string | null;
  severity: InvestigationSeverity;
  priority: InvestigationPriority;
  open_immediately: boolean;
  victim_reference?: string | null;
  incident_date?: string | null;
  incident_description?: string | null;
  reported_loss_amount?: string | null;
  reported_loss_currency?: string | null;
  reporting_channel?: string | null;
}

export interface UpdateInvestigationPayload {
  version: number;
  title?: string;
  description?: string;
  category?: string;
  fraud_typology?: string | null;
  severity?: InvestigationSeverity;
  priority?: InvestigationPriority;
  victim_reference?: string | null;
  incident_description?: string | null;
  reported_loss_amount?: string | null;
  reported_loss_currency?: string | null;
  reporting_channel?: string | null;
}

export type AuditChainStatus = "CHAINED_VERIFIED" | "LEGACY_UNCHAINED" | "INVALID";

export interface InvestigationAuditEvent {
  id: string;
  investigation_id: string;
  actor: UserSummary | null;
  event_type: InvestigationEventType;
  metadata_json: Record<string, unknown>;
  created_at: string;
  chain_seq?: number | null;
  event_hash?: string | null;
  chain_status?: AuditChainStatus;
}

export type IntakeStatus =
  | "DRAFT"
  | "SUBMITTED"
  | "UNDER_REVIEW"
  | "ACCEPTED"
  | "REJECTED"
  | "LINKED_TO_INVESTIGATION";

export type LossConfidence = "CONFIRMED" | "ESTIMATED" | "UNKNOWN";

export type WalletRole = "SUSPECT" | "VICTIM" | "OTHER";

export type IdentifierVerificationStatus =
  | "UNVERIFIED"
  | "FORMAT_VALID"
  | "FORMAT_INVALID"
  | "VERIFIED";

export type IndicatorType =
  | "DOMAIN"
  | "URL"
  | "EMAIL"
  | "PHONE"
  | "SOCIAL_HANDLE"
  | "IMPERSONATED_ENTITY"
  | "SCAM_TECHNIQUE"
  | "OTHER";

export interface IntakeWallet {
  id: string;
  intake_id: string;
  network: ChainNetwork;
  reported_address: string;
  normalized_address: string | null;
  wallet_role: WalletRole;
  reported_exchange_name: string | null;
  label_notes: string | null;
  verification_status: IdentifierVerificationStatus;
  created_at: string;
}

export interface IntakeTransaction {
  id: string;
  intake_id: string;
  network: ChainNetwork;
  reported_tx_hash: string;
  normalized_tx_hash: string | null;
  token_identifier: string | null;
  reported_asset_symbol: string | null;
  reported_amount: string | null;
  reported_currency: string | null;
  tx_timestamp: string | null;
  verification_status: IdentifierVerificationStatus;
  created_at: string;
}

export interface IntakeIndicator {
  id: string;
  intake_id: string;
  indicator_type: IndicatorType;
  reported_value: string;
  notes: string | null;
  verification_status: IdentifierVerificationStatus;
  created_at: string;
}

export interface IntakeEvidenceAttachment {
  id: string;
  intake_id: string;
  original_filename: string;
  content_type: string;
  size_bytes: number;
  sha256_digest: string;
  uploaded_by_id: string;
  uploaded_at: string;
}

export interface IntakeListItem {
  id: string;
  reference_id: string;
  investigation_id: string;
  status: IntakeStatus;
  provenance_status: ProvenanceStatus;
  country: string | null;
  jurisdiction: string | null;
  fraud_category: string | null;
  reported_loss_amount: string | null;
  reported_loss_currency: string | null;
  loss_confidence: LossConfidence;
  wallet_count: number;
  transaction_count: number;
  evidence_count: number;
  version: number;
  submitted_at: string | null;
  created_at: string;
  updated_at: string;
}

export interface IntakeListResponse {
  items: IntakeListItem[];
  total: number;
  page: number;
  page_size: number;
  total_pages: number;
}

export interface IntakeDetail {
  id: string;
  reference_id: string;
  investigation_id: string;
  created_by_id: string;
  status: IntakeStatus;
  provenance_status: ProvenanceStatus;
  rejection_reason: string | null;
  reporter_name: string | null;
  contact_email: string | null;
  contact_phone: string | null;
  preferred_contact_method: string | null;
  country: string | null;
  jurisdiction: string | null;
  incident_description: string;
  incident_date: string | null;
  communication_channel: string | null;
  fraud_category: string | null;
  reported_loss_amount: string | null;
  reported_loss_currency: string | null;
  loss_confidence: LossConfidence;
  investigative_notes: string | null;
  version: number;
  submitted_at: string | null;
  processed_at: string | null;
  created_at: string;
  updated_at: string;
  wallets: IntakeWallet[];
  transactions: IntakeTransaction[];
  indicators: IntakeIndicator[];
  evidence_attachments: IntakeEvidenceAttachment[];
}

export interface IntakeProcessingEvent {
  id: string;
  intake_id: string;
  actor_id: string | null;
  event_type: string;
  metadata_json: Record<string, unknown>;
  created_at: string;
  chain_seq?: number | null;
  event_hash?: string | null;
  chain_status?: AuditChainStatus;
}

export interface ProviderMetadata {
  provider_name: string;
  network: ChainNetwork;
  chain_model: ChainModel;
  retrieved_at: string;
  source_reference: string;
  provenance_status: ProvenanceStatus;
  limitations: string[];
  normalization_version: string;
}

export interface SupportedNetworkInfo {
  network: ChainNetwork;
  chain_model: ChainModel;
  native_symbol: string;
  chain_id: number | null;
  provider_name: string;
  enabled: boolean;
  configured: boolean;
  provenance_status: ProvenanceStatus;
  status_detail: string;
}

export interface ProviderHealthStatus {
  provider_name: string;
  network: ChainNetwork;
  chain_model: ChainModel;
  configured: boolean;
  reachable: boolean;
  provenance_status: ProvenanceStatus;
  latest_block_height: number | null;
  latency_ms: number | null;
  checked_at: string;
  detail: string;
}

export interface NormalizedBlock {
  metadata: ProviderMetadata;
  block_height: number;
  block_hash: string;
  parent_hash: string | null;
  timestamp: string | null;
  tx_count: number | null;
  size_bytes: number | null;
  weight: number | null;
  gas_used: number | null;
  gas_limit: number | null;
}

export interface BitcoinAddressInfo {
  metadata: ProviderMetadata;
  address: string;
  chain_tx_count: number;
  mempool_tx_count: number;
  funded_txo_sum_sats: number;
  spent_txo_sum_sats: number;
  confirmed_balance_sats: number;
  confirmed_balance_btc: string;
  mempool_delta_sats: number;
  mempool_delta_btc: string;
}

export interface BitcoinTxInput {
  prev_txid: string | null;
  prev_vout: number | null;
  is_coinbase: boolean;
  address: string | null;
  value_sats: number | null;
  value_btc: string | null;
}

export interface BitcoinTxOutput {
  index: number;
  address: string | null;
  script_type: string | null;
  value_sats: number;
  value_btc: string;
}

export interface BitcoinTransaction {
  metadata: ProviderMetadata;
  txid: string;
  confirmed: boolean;
  block_height: number | null;
  block_hash: string | null;
  block_time: string | null;
  fee_sats: number | null;
  fee_btc: string | null;
  size_bytes: number | null;
  weight: number | null;
  inputs: BitcoinTxInput[];
  outputs: BitcoinTxOutput[];
}

export interface EvmAddressInfo {
  metadata: ProviderMetadata;
  chain_id: number;
  native_symbol: string;
  address: string;
  balance_wei: string;
  balance_native: string;
  block_tag: string;
}

export interface EvmTransaction {
  metadata: ProviderMetadata;
  chain_id: number;
  native_symbol: string;
  tx_hash: string;
  from_address: string;
  to_address: string | null;
  value_wei: string;
  value_native: string;
  nonce: number;
  gas_limit: number;
  gas_price_wei: string | null;
  block_number: number | null;
  block_hash: string | null;
  transaction_index: number | null;
  receipt_status: "SUCCESS" | "REVERTED" | "PENDING" | "UNKNOWN";
  gas_used: number | null;
  effective_gas_price_wei: string | null;
  contract_created: string | null;
}

export interface WalletProfile {
  id: string;
  network: ChainNetwork;
  chain_model: ChainModel;
  address_original: string;
  address_normalized: string;
  validation_status: string;
  native_symbol: string;
  balance_raw: string | null;
  balance_decimal: string | null;
  balance_status: "AVAILABLE" | "ZERO" | "UNAVAILABLE" | "UNSUPPORTED" | string;
  tx_count: number | null;
  incoming_tx_count: number;
  outgoing_tx_count: number;
  total_incoming_raw: string | null;
  total_incoming_decimal: string | null;
  total_outgoing_raw: string | null;
  total_outgoing_decimal: string | null;
  first_seen_at: string | null;
  last_seen_at: string | null;
  history_complete: boolean;
  provider_name: string;
  source_reference: string;
  provenance_status: ProvenanceStatus;
  limitations: string[];
  retrieved_at: string;
  updated_at: string;
  cached: boolean;
}

export interface NormalizedTransaction {
  id: string;
  network: ChainNetwork;
  chain_model: ChainModel;
  tx_hash: string;
  block_number: number | null;
  block_hash: string | null;
  block_timestamp: string | null;
  confirmed: boolean;
  confirmation_count: number | null;
  from_address: string | null;
  to_address: string | null;
  native_symbol: string;
  value_raw: string | null;
  value_decimal: string | null;
  fee_raw: string | null;
  fee_decimal: string | null;
  gas_used: number | null;
  gas_price_raw: string | null;
  nonce: number | null;
  receipt_status: string;
  input_data_available: boolean | null;
  inputs: Record<string, unknown>[];
  outputs: Record<string, unknown>[];
  provider_name: string;
  source_reference: string;
  provenance_status: ProvenanceStatus;
  limitations: string[];
  retrieved_at: string;
}

export interface TokenTransferItem {
  id: string;
  network: ChainNetwork;
  tx_hash: string;
  transfer_key: string;
  token_contract_address: string | null;
  token_symbol: string | null;
  token_name: string | null;
  token_decimals: number | null;
  metadata_verified: boolean;
  from_address: string | null;
  to_address: string | null;
  amount_raw: string | null;
  amount_decimal: string | null;
  block_number: number | null;
  block_timestamp: string | null;
  log_index: number | null;
  provider_name: string;
  source_reference: string;
  provenance_status: ProvenanceStatus;
  limitations: string[];
  retrieved_at: string;
}

export interface CounterpartyItem {
  id: string;
  network: ChainNetwork;
  counterparty_address: string;
  identity_status: string;
  tx_count: number;
  incoming_count: number;
  outgoing_count: number;
  total_incoming_raw: string | null;
  total_incoming_decimal: string | null;
  total_outgoing_raw: string | null;
  total_outgoing_decimal: string | null;
  first_seen_at: string | null;
  last_seen_at: string | null;
  related_tx_hashes: string[];
  provenance_status: ProvenanceStatus;
  provider_name: string;
  updated_at: string;
}

export interface WalletTimelineItem {
  id: string;
  network: ChainNetwork;
  observation_key: string;
  event_type: string;
  tx_hash: string | null;
  counterparty_address: string | null;
  direction: string;
  asset_symbol: string | null;
  amount_raw: string | null;
  amount_decimal: string | null;
  confirmed: boolean;
  block_number: number | null;
  observed_at: string | null;
  provenance_status: ProvenanceStatus;
  provider_name: string;
  metadata: Record<string, unknown>;
}

export interface IntelligenceIndicatorItem {
  id: string;
  network: ChainNetwork;
  indicator_type: string;
  window_key: string;
  explanation: string;
  supporting_tx_hashes: string[];
  observations: Record<string, unknown>;
  limitations: string[];
  data_source: string;
  provenance_status: ProvenanceStatus;
  detected_at: string;
}

export interface PaginatedWalletTransactions {
  items: NormalizedTransaction[];
  total: number;
  limit: number;
  offset: number;
  history_complete: boolean;
  limitations: string[];
}

export interface PaginatedWalletTransfers {
  items: TokenTransferItem[];
  total: number;
  limit: number;
  offset: number;
  supported: boolean;
  limitations: string[];
}

export interface PaginatedWalletCounterparties {
  items: CounterpartyItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface PaginatedWalletTimeline {
  items: WalletTimelineItem[];
  total: number;
  limit: number;
  offset: number;
}

export interface WalletIndicatorsList {
  items: IntelligenceIndicatorItem[];
  total: number;
  disclaimer: string;
}

export interface InvestigationWalletLink {
  id: string;
  investigation_id: string;
  wallet_profile_id: string;
  intake_id: string | null;
  added_by_user_id: string;
  role_label: string;
  notes: string | null;
  created_at: string;
  wallet: WalletProfile;
}
