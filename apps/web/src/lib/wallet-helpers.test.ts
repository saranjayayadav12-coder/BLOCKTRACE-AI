import assert from "node:assert/strict";
import { describe, it } from "node:test";

import {
  SUPPORTED_WALLET_NETWORKS,
  buildLinkWalletPayload,
  buildWalletWorkspaceHref,
  deriveLinkedWalletsKpi,
  formatWalletLinkError,
  isWalletAlreadyLinked,
  validateWalletLinkInput,
} from "./wallet-helpers.ts";

describe("wallet intelligence helpers", () => {
  it("supports all five SIH26183 networks", () => {
    const nets = SUPPORTED_WALLET_NETWORKS.map((n) => n.value);
    assert.deepEqual(nets, ["bitcoin", "ethereum", "polygon", "bsc", "arbitrum"]);
  });

  it("validates Bitcoin legacy and Bech32 addresses and rejects malformed input", () => {
    assert.equal(
      validateWalletLinkInput("bitcoin", "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa").valid,
      true,
    );
    assert.equal(
      validateWalletLinkInput("bitcoin", "bc1qw508d6qejxtdg4y5r3zarvary0c5xw7kygt080").valid,
      true,
    );
    assert.equal(validateWalletLinkInput("bitcoin", "not-a-btc-address").valid, false);
    assert.equal(validateWalletLinkInput("bitcoin", "   ").valid, false);
  });

  it("validates EVM 20-byte hex addresses across Ethereum, Polygon, BSC, and Arbitrum", () => {
    const valid = "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045";
    for (const net of ["ethereum", "polygon", "bsc", "arbitrum"] as const) {
      assert.equal(validateWalletLinkInput(net, valid).valid, true);
      assert.equal(validateWalletLinkInput(net, "0x1234").valid, false);
    }
  });

  it("prevents duplicate wallet linking (case-insensitive for EVM, exact for BTC)", () => {
    const linked = [
      {
        wallet: {
          network: "ethereum" as const,
          address_original: "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045",
          address_normalized: "0xd8da6bf26964af9d7eed9e03e53415d37aa96045",
        },
      },
      {
        wallet: {
          network: "bitcoin" as const,
          address_original: "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
          address_normalized: "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
        },
      },
    ] as Parameters<typeof isWalletAlreadyLinked>[0];

    assert.equal(
      isWalletAlreadyLinked(linked, "ethereum", "0xd8da6bf26964af9d7eed9e03e53415d37aa96045"),
      true,
    );
    assert.equal(
      isWalletAlreadyLinked(linked, "polygon", "0xd8da6bf26964af9d7eed9e03e53415d37aa96045"),
      false,
    );
    assert.equal(
      isWalletAlreadyLinked(linked, "bitcoin", "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"),
      true,
    );
    assert.equal(isWalletAlreadyLinked([], "bitcoin", "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"), false);
  });

  it("builds link payload with optional intake_id and encodes workspace URLs", () => {
    const withIntake = buildLinkWalletPayload({
      network: "ethereum",
      address: " 0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045 ",
      intakeId: "intake-123",
      notes: "Reported in victim complaint",
    });
    assert.equal(withIntake.intake_id, "intake-123");
    assert.equal(withIntake.address, "0xd8dA6BF26964aF9D7eEd9e03E53415D37aA96045");
    assert.equal(withIntake.role_label, "REPORTED_WALLET");

    const withoutIntake = buildLinkWalletPayload({
      network: "bitcoin",
      address: "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
      intakeId: "",
    });
    assert.equal("intake_id" in withoutIntake, false);

    assert.equal(
      buildWalletWorkspaceHref("bitcoin", "1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa"),
      "/explorer/bitcoin/1A1zP1eP5QGefi2DMPTfTL5SLmv7DivfNa",
    );
  });

  it("formats permission and API errors honestly", () => {
    assert.match(formatWalletLinkError(403, "Forbidden"), /permission denied/i);
    assert.match(formatWalletLinkError(401, "Unauthorized"), /sign in/i);
    assert.equal(formatWalletLinkError(503, "Provider unavailable"), "Provider unavailable");
  });

  it("derives Linked Wallets KPI provenance strictly from underlying records", () => {
    // 1. Zero linked wallets -> no provenance badge (never falsely LIVE or UNAVAILABLE)
    const empty = deriveLinkedWalletsKpi([]);
    assert.equal(empty.count, 0);
    assert.equal(empty.provenanceStatus, null);
    assert.equal(empty.supportingText, "No wallets linked yet");

    // 2. Single LIVE wallet with complete history
    const oneLive = deriveLinkedWalletsKpi([
      { wallet: { provenance_status: "LIVE", history_complete: true } },
    ]);
    assert.equal(oneLive.count, 1);
    assert.equal(oneLive.provenanceStatus, "LIVE");
    assert.equal(oneLive.supportingText, "1 synced from provider");

    // 3. Single LIVE wallet with partial/bounded history
    const onePartial = deriveLinkedWalletsKpi([
      { wallet: { provenance_status: "LIVE", history_complete: false } },
    ]);
    assert.equal(onePartial.provenanceStatus, "LIVE");
    assert.match(onePartial.supportingText, /1 partial history/);

    // 4. Linked wallet whose provider data is UNAVAILABLE
    const oneUnavail = deriveLinkedWalletsKpi([
      { wallet: { provenance_status: "UNAVAILABLE", history_complete: false } },
    ]);
    assert.equal(oneUnavail.provenanceStatus, "UNAVAILABLE");
    assert.equal(oneUnavail.supportingText, "1 unavailable");

    // 5. Multiple wallets with mixed states (never falsely presented as fully LIVE)
    const mixed = deriveLinkedWalletsKpi([
      { wallet: { provenance_status: "LIVE", history_complete: true } },
      { wallet: { provenance_status: "UNAVAILABLE", history_complete: false } },
    ]);
    assert.equal(mixed.count, 2);
    assert.equal(mixed.provenanceStatus, "UNAVAILABLE");
    assert.match(mixed.supportingText, /1 live, 1 unavailable/);

    // 6. All VERIFIED wallets
    const allVerified = deriveLinkedWalletsKpi([
      { wallet: { provenance_status: "VERIFIED", history_complete: true } },
    ]);
    assert.equal(allVerified.provenanceStatus, "VERIFIED");

    // 7. API failure overrides to UNAVAILABLE
    const apiErr = deriveLinkedWalletsKpi([], { error: "503 Service Unavailable" });
    assert.equal(apiErr.provenanceStatus, "UNAVAILABLE");
    assert.equal(apiErr.supportingText, "Wallet lookup unavailable");

    // 8. Missing/unknown provenance fails closed to UNAVAILABLE
    const missingProv = deriveLinkedWalletsKpi([{ wallet: { provenance_status: null } }]);
    assert.equal(missingProv.provenanceStatus, "UNAVAILABLE");

    // 9. Loading state avoids flashing UNAVAILABLE
    const loading = deriveLinkedWalletsKpi([], { loading: true });
    assert.equal(loading.provenanceStatus, null);
  });
});
