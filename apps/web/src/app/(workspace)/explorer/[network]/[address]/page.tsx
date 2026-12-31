"use client";

import type {
  ChainNetwork,
  NormalizedTransaction,
  PaginatedWalletCounterparties,
  PaginatedWalletTimeline,
  PaginatedWalletTransactions,
  PaginatedWalletTransfers,
  WalletIndicatorsList,
  WalletProfile,
} from "@blocktrace/shared-types";
import {
  Alert,
  Badge,
  Button,
  EmptyState,
  MonoValue,
  Panel,
  ProvenanceBadge,
  TimestampDisplay,
} from "@blocktrace/ui";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useCallback, useEffect, useState } from "react";

import {
  ApiRequestError,
  fetchWalletCounterparties,
  fetchWalletIndicators,
  fetchWalletProfile,
  fetchWalletTimeline,
  fetchWalletTransactions,
  fetchWalletTransfers,
} from "@/lib/api-client";

type TabId = "timeline" | "transactions" | "transfers" | "counterparties" | "indicators";

const ALLOWED_NETWORKS = new Set<string>(["bitcoin", "ethereum", "polygon", "bsc", "arbitrum"]);

function shortHash(value: string | null | undefined, head = 10, tail = 8): string {
  if (!value) return "—";
  if (value.length <= head + tail + 3) return value;
  return `${value.slice(0, head)}…${value.slice(-tail)}`;
}

export default function WalletIntelligencePage() {
  const params = useParams<{ network: string; address: string }>();
  const rawNetwork = decodeURIComponent(params.network ?? "").toLowerCase();
  const rawAddress = decodeURIComponent(params.address ?? "");
  const validNetwork = ALLOWED_NETWORKS.has(rawNetwork);
  const network = rawNetwork as ChainNetwork;

  const [tab, setTab] = useState<TabId>("timeline");
  const [profile, setProfile] = useState<WalletProfile | null>(null);
  const [txs, setTxs] = useState<PaginatedWalletTransactions | null>(null);
  const [transfers, setTransfers] = useState<PaginatedWalletTransfers | null>(null);
  const [counterparties, setCounterparties] = useState<PaginatedWalletCounterparties | null>(null);
  const [timeline, setTimeline] = useState<PaginatedWalletTimeline | null>(null);
  const [indicators, setIndicators] = useState<WalletIndicatorsList | null>(null);
  const [selectedTx, setSelectedTx] = useState<NormalizedTransaction | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAll = useCallback(
    async (forceRefresh = false) => {
      if (!validNetwork || !rawAddress) return;
      if (forceRefresh) {
        setRefreshing(true);
      } else {
        setLoading(true);
      }
      setError(null);
      try {
        const prof = await fetchWalletProfile(network, rawAddress, forceRefresh);
        setProfile(prof);
        const [txRes, trRes, cpRes, tlRes, indRes] = await Promise.all([
          fetchWalletTransactions(network, rawAddress, 25, 0),
          fetchWalletTransfers(network, rawAddress, 25, 0),
          fetchWalletCounterparties(network, rawAddress, 25, 0),
          fetchWalletTimeline(network, rawAddress, 25, 0),
          fetchWalletIndicators(network, rawAddress),
        ]);
        setTxs(txRes);
        setTransfers(trRes);
        setCounterparties(cpRes);
        setTimeline(tlRes);
        setIndicators(indRes);
      } catch (err) {
        if (err instanceof ApiRequestError) {
          setError(`${err.message} (HTTP ${err.status})`);
        } else {
          setError("Unable to retrieve wallet intelligence from the backend.");
        }
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [validNetwork, network, rawAddress],
  );

  useEffect(() => {
    void loadAll(false);
  }, [loadAll]);

  if (!validNetwork) {
    return (
      <div className="space-y-4">
        <EmptyState
          title="Unsupported blockchain network"
          description={`Network "${rawNetwork}" is not configured in BLOCKTRACE AI.`}
        />
        <Link href="/explorer" className="text-sm text-bt-accent hover:underline">
          ← Back to Blockchain Explorer
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4 border-b border-bt-border pb-4">
        <div className="min-w-0 space-y-1.5">
          <div className="flex flex-wrap items-center gap-2 text-xs text-bt-text-muted">
            <Link href="/explorer" className="hover:text-bt-text-primary">
              Explorer
            </Link>
            <span>/</span>
            <span className="uppercase tracking-wider text-bt-text-secondary">{network}</span>
            {profile ? <ProvenanceBadge status={profile.provenance_status} /> : null}
            {profile?.cached ? <Badge tone="neutral">CACHED</Badge> : null}
          </div>
          <h1 className="break-all font-mono text-base font-semibold text-bt-text-primary md:text-lg">
            {profile?.address_original ?? rawAddress}
          </h1>
          {profile ? (
            <div className="flex flex-wrap items-center gap-2 text-[11px] text-bt-text-muted">
              <span>Model: {profile.chain_model}</span>
              <span>· Provider: {profile.provider_name}</span>
              <span>· Retrieved:</span>
              <TimestampDisplay isoTimestamp={profile.retrieved_at} />
            </div>
          ) : null}
        </div>
        <Button
          variant="secondary"
          disabled={loading || refreshing}
          loading={refreshing}
          onClick={() => void loadAll(true)}
        >
          Refresh Live Data
        </Button>
      </div>

      {error ? <Alert tone="warning" title="Provider / API Error" description={error} /> : null}

      {loading ? (
        <Panel title="Loading">
          <p className="py-6 text-center text-sm text-bt-text-muted">
            Retrieving live wallet intelligence from configured blockchain provider…
          </p>
        </Panel>
      ) : null}

      {profile && !loading ? (
        <>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
            <Panel title={`Balance (${profile.balance_status})`}>
              <p className="font-mono text-lg font-semibold text-bt-text-primary">
                {profile.balance_decimal !== null
                  ? `${profile.balance_decimal} ${profile.native_symbol}`
                  : "UNAVAILABLE"}
              </p>
              {profile.balance_raw !== null ? (
                <p className="mt-1 truncate font-mono text-[11px] text-bt-text-muted">
                  Raw: {profile.balance_raw}
                </p>
              ) : null}
            </Panel>

            <Panel title="Observed Transactions">
              <p className="font-mono text-lg font-semibold text-bt-text-primary">
                {txs?.total ?? 0}
                {profile.tx_count !== null && profile.tx_count !== (txs?.total ?? 0)
                  ? ` / ${profile.tx_count}`
                  : ""}
              </p>
              <p className="mt-1 text-[11px] text-bt-text-muted">
                {profile.history_complete ? "Complete history" : "Partial / bounded subset"}
              </p>
            </Panel>

            <Panel title="Incoming / Outgoing">
              <p className="font-mono text-lg font-semibold text-bt-text-primary">
                {profile.incoming_tx_count} / {profile.outgoing_tx_count}
              </p>
              <p className="mt-1 truncate font-mono text-[11px] text-bt-text-muted">
                In: {profile.total_incoming_decimal ?? "—"} · Out:{" "}
                {profile.total_outgoing_decimal ?? "—"}
              </p>
            </Panel>

            <Panel title="Latest Observed Activity">
              {profile.last_seen_at ? (
                <TimestampDisplay isoTimestamp={profile.last_seen_at} />
              ) : (
                <p className="font-mono text-xs text-bt-text-muted">Unconfirmed / N/A</p>
              )}
              <p className="mt-1 text-[11px] text-bt-text-muted">
                First: {profile.first_seen_at ? profile.first_seen_at.slice(0, 10) : "N/A"}
              </p>
            </Panel>
          </div>

          {!profile.history_complete || profile.limitations.length > 0 ? (
            <Alert
              tone="warning"
              title="Provenance & Data Limitations"
              description={
                [
                  !profile.history_complete
                    ? "History shown is a bounded subset from the provider. Do not treat counts or totals as complete lifetime history."
                    : "",
                  ...profile.limitations,
                ]
                  .filter(Boolean)
                  .join(" • ")
              }
            />
          ) : null}

          <div className="flex flex-wrap gap-2 border-b border-bt-border pb-2">
            {(
              [
                ["timeline", `Timeline (${timeline?.total ?? 0})`],
                ["transactions", `Transactions (${txs?.total ?? 0})`],
                ["transfers", `Token Transfers (${transfers?.total ?? 0})`],
                ["counterparties", `Counterparties (${counterparties?.total ?? 0})`],
                ["indicators", `Indicators (${indicators?.total ?? 0})`],
              ] as Array<[TabId, string]>
            ).map(([id, label]) => (
              <Button
                key={id}
                variant={tab === id ? "primary" : "secondary"}
                size="sm"
                onClick={() => setTab(id)}
              >
                {label}
              </Button>
            ))}
          </div>

          {tab === "timeline" ? (
            <Panel title="Chronological Wallet Activity Timeline">
              {timeline && timeline.items.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[680px] text-left text-xs">
                    <thead className="border-b border-bt-border text-bt-text-muted">
                      <tr>
                        <th className="px-3 py-2">Timestamp (UTC)</th>
                        <th className="px-3 py-2">Event</th>
                        <th className="px-3 py-2">Direction</th>
                        <th className="px-3 py-2">Amount</th>
                        <th className="px-3 py-2">Counterparty</th>
                        <th className="px-3 py-2">Provenance</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-bt-border">
                      {timeline.items.map((item) => (
                        <tr key={item.id}>
                          <td className="px-3 py-2 font-mono">
                            {item.observed_at ? (
                              <TimestampDisplay isoTimestamp={item.observed_at} />
                            ) : (
                              "Unconfirmed"
                            )}
                          </td>
                          <td className="px-3 py-2 font-medium text-bt-text-primary">
                            {item.event_type}
                          </td>
                          <td className="px-3 py-2">{item.direction}</td>
                          <td className="px-3 py-2 font-mono">
                            {item.amount_decimal ?? "—"} {item.asset_symbol ?? ""}
                          </td>
                          <td className="px-3 py-2 font-mono">
                            {shortHash(item.counterparty_address)}
                          </td>
                          <td className="px-3 py-2">
                            <ProvenanceBadge status={item.provenance_status} />
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState
                  title="No timeline events"
                  description="No activity observations retrieved for this wallet."
                />
              )}
            </Panel>
          ) : null}

          {tab === "transactions" ? (
            <div className="space-y-4">
              <Panel title="Normalized Transactions">
                {txs && txs.items.length > 0 ? (
                  <div className="overflow-x-auto">
                    <table className="w-full min-w-[760px] text-left text-xs">
                      <thead className="border-b border-bt-border text-bt-text-muted">
                        <tr>
                          <th className="px-3 py-2">Tx Hash</th>
                          <th className="px-3 py-2">Block</th>
                          <th className="px-3 py-2">From</th>
                          <th className="px-3 py-2">To</th>
                          <th className="px-3 py-2">Value</th>
                          <th className="px-3 py-2">Status</th>
                          <th className="px-3 py-2">Timestamp</th>
                        </tr>
                      </thead>
                      <tbody className="divide-y divide-bt-border">
                        {txs.items.map((tx) => (
                          <tr
                            key={tx.id}
                            onClick={() => setSelectedTx(tx)}
                            className="cursor-pointer hover:bg-bt-surface-elevated"
                          >
                            <td className="px-3 py-2 font-mono text-bt-accent">
                              {shortHash(tx.tx_hash)}
                            </td>
                            <td className="px-3 py-2 font-mono">
                              {tx.block_number ?? "Mempool"}
                            </td>
                            <td className="px-3 py-2 font-mono">{shortHash(tx.from_address)}</td>
                            <td className="px-3 py-2 font-mono">{shortHash(tx.to_address)}</td>
                            <td className="px-3 py-2 font-mono">
                              {tx.value_decimal ?? "—"} {tx.native_symbol}
                            </td>
                            <td className="px-3 py-2">{tx.receipt_status}</td>
                            <td className="px-3 py-2 font-mono">
                              {tx.block_timestamp ? (
                                <TimestampDisplay isoTimestamp={tx.block_timestamp} />
                              ) : (
                                "Unconfirmed"
                              )}
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                ) : (
                  <EmptyState
                    title="No transactions retrieved"
                    description="Provider returned zero observed transactions for this wallet."
                  />
                )}
              </Panel>

              {selectedTx ? (
                <Panel
                  title="Transaction Detail"
                  actions={
                    <Button variant="secondary" size="sm" onClick={() => setSelectedTx(null)}>
                      Close
                    </Button>
                  }
                >
                  <div className="space-y-3 text-xs">
                    <MonoValue value={selectedTx.tx_hash} />
                    <div className="grid gap-2 sm:grid-cols-2">
                      <p>
                        <span className="text-bt-text-muted">Network:</span> {selectedTx.network} (
                        {selectedTx.chain_model})
                      </p>
                      <p>
                        <span className="text-bt-text-muted">Block:</span>{" "}
                        {selectedTx.block_number ?? "Unconfirmed"}
                      </p>
                      <p className="break-all">
                        <span className="text-bt-text-muted">From:</span>{" "}
                        <span className="font-mono">{selectedTx.from_address ?? "—"}</span>
                      </p>
                      <p className="break-all">
                        <span className="text-bt-text-muted">To:</span>{" "}
                        <span className="font-mono">{selectedTx.to_address ?? "—"}</span>
                      </p>
                      <p>
                        <span className="text-bt-text-muted">Amount:</span>{" "}
                        <span className="font-mono">
                          {selectedTx.value_decimal ?? "—"} {selectedTx.native_symbol}
                        </span>
                      </p>
                      <p>
                        <span className="text-bt-text-muted">Fee:</span>{" "}
                        <span className="font-mono">{selectedTx.fee_decimal ?? "N/A"}</span>
                      </p>
                      <p>
                        <span className="text-bt-text-muted">Status:</span>{" "}
                        {selectedTx.receipt_status}
                      </p>
                      <p>
                        <span className="text-bt-text-muted">Provider:</span>{" "}
                        {selectedTx.provider_name}
                      </p>
                    </div>
                    {selectedTx.chain_model === "BITCOIN_UTXO" ? (
                      <p className="text-[11px] text-bt-text-muted">
                        UTXO structure: {selectedTx.inputs.length} input(s) /{" "}
                        {selectedTx.outputs.length} output(s).
                      </p>
                    ) : null}
                  </div>
                </Panel>
              ) : null}
            </div>
          ) : null}

          {tab === "transfers" ? (
            <Panel title="ERC-20 Token Transfers">
              {transfers && !transfers.supported ? (
                <EmptyState
                  title="ERC-20 transfers not applicable"
                  description="Bitcoin uses the UTXO model and does not support ERC-20 token transfers."
                />
              ) : transfers && transfers.items.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[760px] text-left text-xs">
                    <thead className="border-b border-bt-border text-bt-text-muted">
                      <tr>
                        <th className="px-3 py-2">Token</th>
                        <th className="px-3 py-2">Contract</th>
                        <th className="px-3 py-2">Amount</th>
                        <th className="px-3 py-2">From</th>
                        <th className="px-3 py-2">To</th>
                        <th className="px-3 py-2">Tx Hash</th>
                        <th className="px-3 py-2">Metadata</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-bt-border">
                      {transfers.items.map((tr) => (
                        <tr key={tr.id}>
                          <td className="px-3 py-2 font-medium">{tr.token_symbol ?? "UNKNOWN"}</td>
                          <td className="px-3 py-2 font-mono">
                            {shortHash(tr.token_contract_address)}
                          </td>
                          <td className="px-3 py-2 font-mono">
                            {tr.amount_decimal ?? tr.amount_raw ?? "—"}
                          </td>
                          <td className="px-3 py-2 font-mono">{shortHash(tr.from_address)}</td>
                          <td className="px-3 py-2 font-mono">{shortHash(tr.to_address)}</td>
                          <td className="px-3 py-2 font-mono">{shortHash(tr.tx_hash)}</td>
                          <td className="px-3 py-2">
                            <Badge tone={tr.metadata_verified ? "success" : "warning"}>
                              {tr.metadata_verified ? "RETURNED" : "INCOMPLETE"}
                            </Badge>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState
                  title="No ERC-20 transfers observed"
                  description="No ERC-20 token transfers were returned in the bounded provider query."
                />
              )}
            </Panel>
          ) : null}

          {tab === "counterparties" ? (
            <Panel title="Observed Direct Counterparties">
              {counterparties && counterparties.items.length > 0 ? (
                <div className="overflow-x-auto">
                  <table className="w-full min-w-[740px] text-left text-xs">
                    <thead className="border-b border-bt-border text-bt-text-muted">
                      <tr>
                        <th className="px-3 py-2">Counterparty Address</th>
                        <th className="px-3 py-2">Identity</th>
                        <th className="px-3 py-2">Txs</th>
                        <th className="px-3 py-2">In / Out</th>
                        <th className="px-3 py-2">First Seen</th>
                        <th className="px-3 py-2">Last Seen</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-bt-border">
                      {counterparties.items.map((cp) => (
                        <tr key={cp.id}>
                          <td className="px-3 py-2 font-mono">
                            <Link
                              href={`/explorer/${encodeURIComponent(network)}/${encodeURIComponent(cp.counterparty_address)}`}
                              className="text-bt-accent hover:underline"
                            >
                              {shortHash(cp.counterparty_address, 12, 10)}
                            </Link>
                          </td>
                          <td className="px-3 py-2">
                            <Badge tone="neutral">{cp.identity_status}</Badge>
                          </td>
                          <td className="px-3 py-2 font-mono">{cp.tx_count}</td>
                          <td className="px-3 py-2 font-mono">
                            {cp.incoming_count} / {cp.outgoing_count}
                          </td>
                          <td className="px-3 py-2 font-mono">
                            {cp.first_seen_at ? cp.first_seen_at.slice(0, 10) : "—"}
                          </td>
                          <td className="px-3 py-2 font-mono">
                            {cp.last_seen_at ? cp.last_seen_at.slice(0, 10) : "—"}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <EmptyState
                  title="No counterparties observed"
                  description="No direct counterparty interactions were extracted from the fetched transactions."
                />
              )}
            </Panel>
          ) : null}

          {tab === "indicators" ? (
            <div className="space-y-3">
              <p className="text-xs text-bt-text-muted">
                {indicators?.disclaimer ??
                  "Indicators reflect observed on-chain patterns only and do not constitute proof of fraud."}
              </p>
              {indicators && indicators.items.length > 0 ? (
                indicators.items.map((ind) => (
                  <Panel
                    key={ind.id}
                    title={ind.indicator_type}
                    actions={<ProvenanceBadge status={ind.provenance_status} />}
                  >
                    <p className="text-xs text-bt-text-secondary">{ind.explanation}</p>
                    <p className="mt-2 text-[11px] text-bt-text-muted">
                      Source: {ind.data_source} · Supporting txs: {ind.supporting_tx_hashes.length}
                    </p>
                    {ind.supporting_tx_hashes.length > 0 ? (
                      <p className="mt-1 break-all font-mono text-[11px] text-bt-text-muted">
                        {ind.supporting_tx_hashes
                          .slice(0, 5)
                          .map((h) => shortHash(h))
                          .join(", ")}
                      </p>
                    ) : null}
                  </Panel>
                ))
              ) : (
                <Panel title="Indicators">
                  <EmptyState
                    title="No basic indicators triggered"
                    description="None of the transparent pattern checks matched the observed transaction subset."
                  />
                </Panel>
              )}
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
