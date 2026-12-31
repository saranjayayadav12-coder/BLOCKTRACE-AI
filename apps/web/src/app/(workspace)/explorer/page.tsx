"use client";

import Link from "next/link";
import type {
  BitcoinAddressInfo,
  BitcoinTransaction,
  ChainNetwork,
  EvmAddressInfo,
  EvmTransaction,
  NormalizedBlock,
  ProviderHealthStatus,
  SupportedNetworkInfo,
} from "@blocktrace/shared-types";
import {
  Alert,
  Badge,
  Button,
  EmptyState,
  ErrorState,
  Input,
  LoadingIndicator,
  MonoValue,
  NetworkLabel,
  PageContainer,
  Panel,
  ProvenanceBadge,
  ResponsiveGrid,
  SectionHeader,
  Select,
  TimestampDisplay,
} from "@blocktrace/ui";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import {
  ApiRequestError,
  fetchAddressInfo,
  fetchLatestBlock,
  fetchProviderHealth,
  fetchSupportedNetworks,
  fetchTransactionInfo,
} from "@/lib/api-client";

type LookupMode = "block" | "address" | "transaction";
type LookupResult =
  | { kind: "block"; data: NormalizedBlock }
  | { kind: "address"; data: BitcoinAddressInfo | EvmAddressInfo }
  | { kind: "transaction"; data: BitcoinTransaction | EvmTransaction };

function isBitcoinAddress(data: BitcoinAddressInfo | EvmAddressInfo): data is BitcoinAddressInfo {
  return "confirmed_balance_btc" in data;
}

function isBitcoinTx(data: BitcoinTransaction | EvmTransaction): data is BitcoinTransaction {
  return "txid" in data;
}

export default function ExplorerPage() {
  const [networks, setNetworks] = useState<SupportedNetworkInfo[]>([]);
  const [health, setHealth] = useState<Record<string, ProviderHealthStatus>>({});
  const [loading, setLoading] = useState(true);
  const [checkingHealth, setCheckingHealth] = useState(false);
  const [networkError, setNetworkError] = useState<string | null>(null);

  const [selectedNetwork, setSelectedNetwork] = useState<ChainNetwork>("bitcoin");
  const [mode, setMode] = useState<LookupMode>("block");
  const [query, setQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [lookupError, setLookupError] = useState<string | null>(null);
  const [result, setResult] = useState<LookupResult | null>(null);

  const loadNetworks = useCallback(async () => {
    setLoading(true);
    setNetworkError(null);
    try {
      const list = await fetchSupportedNetworks();
      setNetworks(list);
    } catch (err) {
      setNetworkError(
        err instanceof ApiRequestError ? err.message : "Unable to load supported networks.",
      );
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadNetworks();
  }, [loadNetworks]);

  const handleCheckHealth = async () => {
    setCheckingHealth(true);
    setNetworkError(null);
    try {
      const statuses = await fetchProviderHealth();
      const map: Record<string, ProviderHealthStatus> = {};
      for (const s of statuses) {
        map[s.network] = s;
      }
      setHealth(map);
    } catch (err) {
      setNetworkError(
        err instanceof ApiRequestError ? err.message : "Unable to probe blockchain providers.",
      );
    } finally {
      setCheckingHealth(false);
    }
  };

  const handleLookup = async (e: FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    setSearching(true);
    setLookupError(null);
    setResult(null);
    try {
      if (mode === "block") {
        const data = await fetchLatestBlock(selectedNetwork);
        setResult({ kind: "block", data });
      } else if (mode === "address") {
        const trimmed = query.trim();
        if (!trimmed) {
          setLookupError("Enter a wallet address to look up.");
          return;
        }
        const data = await fetchAddressInfo(selectedNetwork, trimmed);
        setResult({ kind: "address", data });
      } else {
        const trimmed = query.trim();
        if (!trimmed) {
          setLookupError("Enter a transaction hash or txid to look up.");
          return;
        }
        const data = await fetchTransactionInfo(selectedNetwork, trimmed);
        setResult({ kind: "transaction", data });
      }
    } catch (err) {
      setLookupError(
        err instanceof ApiRequestError ? err.message : "Blockchain lookup failed.",
      );
    } finally {
      setSearching(false);
    }
  };

  if (loading) {
    return (
      <PageContainer className="flex min-h-[40vh] items-center justify-center">
        <LoadingIndicator label="Loading blockchain provider registry…" />
      </PageContainer>
    );
  }

  return (
    <PageContainer className="space-y-6">
      <div className="flex flex-wrap items-center gap-2">
        <Badge tone="neutral">Phase 06 — Provider Gateway</Badge>
      </div>

      <SectionHeader
        title="Blockchain Explorer"
        description="Query real, provenance-tagged blockchain blocks, addresses, and transactions through configured provider adapters."
        actions={
          <Button
            variant="secondary"
            size="sm"
            loading={checkingHealth}
            onClick={() => void handleCheckHealth()}
          >
            Check Provider Health
          </Button>
        }
      />

      {networkError ? <ErrorState title="Provider status error" description={networkError} /> : null}

      <Panel
        title="Supported Networks & Provider Status"
        description="Status reflects real server-side configuration and live probes. No simulated or fallback blockchain data is ever shown."
      >
        {networks.length === 0 ? (
          <EmptyState
            title="No networks returned"
            description="Verify the backend API is running and accessible."
          />
        ) : (
          <ResponsiveGrid columns={3}>
            {networks.map((net) => {
              const probe = health[net.network];
              const badgeStatus = probe ? probe.provenance_status : net.provenance_status;
              return (
                <div
                  key={net.network}
                  className="space-y-2 rounded-[var(--bt-radius-md)] border border-[var(--bt-border-subtle)] bg-[var(--bt-surface-muted)] p-3 text-xs"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <NetworkLabel network={net.network} />
                    <ProvenanceBadge status={badgeStatus} />
                  </div>
                  <p className="font-mono text-[11px] text-bt-text-secondary">
                    {net.provider_name} · {net.chain_model}
                  </p>
                  <p className="text-[11px] text-bt-text-muted">
                    {probe ? probe.detail : net.status_detail}
                  </p>
                  {probe?.latest_block_height !== null && probe?.latest_block_height !== undefined ? (
                    <p className="font-mono text-[11px] text-bt-text-primary">
                      Tip height: {probe.latest_block_height} ({probe.latency_ms ?? "?"} ms)
                    </p>
                  ) : null}
                </div>
              );
            })}
          </ResponsiveGrid>
        )}
      </Panel>

      <Panel
        title="Live Chain Lookup"
        description="Retrieves live data from configured providers only. Unconfigured EVM networks require ALCHEMY_API_KEY."
      >
        <form onSubmit={(e) => void handleLookup(e)} className="grid gap-3 sm:grid-cols-4">
          <Select
            aria-label="Network"
            value={selectedNetwork}
            onChange={(e) => {
              setSelectedNetwork(e.target.value as ChainNetwork);
              setResult(null);
              setLookupError(null);
            }}
          >
            {networks.map((net) => (
              <option key={net.network} value={net.network}>
                {net.network} ({net.native_symbol})
              </option>
            ))}
          </Select>

          <Select
            aria-label="Lookup mode"
            value={mode}
            onChange={(e) => {
              setMode(e.target.value as LookupMode);
              setResult(null);
              setLookupError(null);
            }}
          >
            <option value="block">Latest Block</option>
            <option value="address">Address</option>
            <option value="transaction">Transaction</option>
          </Select>

          <Input
            aria-label="Identifier"
            monospace
            disabled={mode === "block" || searching}
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={
              mode === "block"
                ? "Tip block (no input needed)"
                : mode === "address"
                  ? "Wallet address"
                  : "Transaction hash / txid"
            }
          />

          <Button type="submit" variant="primary" loading={searching}>
            Query Live Provider
          </Button>
        </form>
      </Panel>

      {lookupError ? (
        <Alert tone="warning" title="Lookup unavailable" description={lookupError} />
      ) : null}

      {result ? (
        <Panel
          title={
            result.kind === "block"
              ? `Latest Block — ${result.data.metadata.network}`
              : result.kind === "address"
                ? `Address Info — ${result.data.metadata.network}`
                : `Transaction — ${result.data.metadata.network}`
          }
          actions={<ProvenanceBadge status={result.data.metadata.provenance_status} />}
        >
          <div className="space-y-4 text-xs">
            <div className="flex flex-wrap items-center gap-3 text-[11px] text-bt-text-muted">
              <span>Provider: {result.data.metadata.provider_name}</span>
              <span>Model: {result.data.metadata.chain_model}</span>
              <span>Norm: v{result.data.metadata.normalization_version}</span>
              <TimestampDisplay isoTimestamp={result.data.metadata.retrieved_at} />
            </div>

            {result.kind === "block" ? (
              <div className="space-y-2">
                <p className="font-mono text-bt-text-primary">
                  Height: {result.data.block_height} · Tx count: {result.data.tx_count ?? "n/a"}
                </p>
                <MonoValue value={result.data.block_hash} />
                {result.data.timestamp ? (
                  <TimestampDisplay isoTimestamp={result.data.timestamp} />
                ) : null}
              </div>
            ) : result.kind === "address" ? (
              isBitcoinAddress(result.data) ? (
                <div className="space-y-1.5 font-mono text-bt-text-primary">
                  <MonoValue value={result.data.address} />
                  <p>
                    Confirmed balance: {result.data.confirmed_balance_btc} BTC (
                    {result.data.confirmed_balance_sats} sats)
                  </p>
                  <p className="text-bt-text-secondary">
                    Chain txs: {result.data.chain_tx_count} · Mempool txs:{" "}
                    {result.data.mempool_tx_count}
                  </p>
                  <div className="pt-2">
                    <Link
                      href={`/explorer/${encodeURIComponent(result.data.metadata.network)}/${encodeURIComponent(result.data.address)}`}
                      className="text-xs font-sans font-medium text-bt-accent hover:underline"
                    >
                      Open Full Wallet Intelligence Workspace →
                    </Link>
                  </div>
                </div>
              ) : (
                <div className="space-y-1.5 font-mono text-bt-text-primary">
                  <MonoValue value={result.data.address} />
                  <p>
                    Balance: {result.data.balance_native} {result.data.native_symbol} (
                    {result.data.balance_wei} wei)
                  </p>
                  <p className="text-bt-text-secondary">Chain ID: {result.data.chain_id}</p>
                  <div className="pt-2">
                    <Link
                      href={`/explorer/${encodeURIComponent(result.data.metadata.network)}/${encodeURIComponent(result.data.address)}`}
                      className="text-xs font-sans font-medium text-bt-accent hover:underline"
                    >
                      Open Full Wallet Intelligence Workspace →
                    </Link>
                  </div>
                </div>
              )
            ) : isBitcoinTx(result.data) ? (
              <div className="space-y-2">
                <MonoValue value={result.data.txid} />
                <p className="font-mono text-bt-text-primary">
                  Confirmed: {result.data.confirmed ? "Yes" : "No"} · Block:{" "}
                  {result.data.block_height ?? "unconfirmed"} · Fee:{" "}
                  {result.data.fee_btc ?? "n/a"} BTC
                </p>
                <p className="text-bt-text-secondary">
                  Inputs: {result.data.inputs.length} · Outputs: {result.data.outputs.length}
                </p>
              </div>
            ) : (
              <div className="space-y-2">
                <MonoValue value={result.data.tx_hash} />
                <p className="font-mono text-bt-text-primary">
                  Value: {result.data.value_native} {result.data.native_symbol} · Status:{" "}
                  {result.data.receipt_status}
                </p>
                <p className="font-mono text-bt-text-secondary">
                  From: {result.data.from_address} → To: {result.data.to_address ?? "Contract create"}
                </p>
              </div>
            )}

            {result.data.metadata.limitations.length > 0 ? (
              <ul className="list-disc space-y-0.5 pl-4 text-[11px] text-bt-text-muted">
                {result.data.metadata.limitations.map((lim) => (
                  <li key={lim}>{lim}</li>
                ))}
              </ul>
            ) : null}
          </div>
        </Panel>
      ) : null}
    </PageContainer>
  );
}
