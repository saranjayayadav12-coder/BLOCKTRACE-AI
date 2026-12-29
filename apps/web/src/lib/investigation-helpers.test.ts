import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  formatLossAmount,
  validateCreateInvestigationInput,
} from "./investigation-helpers.ts";

describe("investigation helpers", () => {
  it("validates required title, description, and category", () => {
    assert.match(
      validateCreateInvestigationInput({
        title: "ab",
        description: "valid description",
        category: "Fraud",
        reportedLossAmount: "",
        reportedLossCurrency: "USD",
      }) ?? "",
      /Title/,
    );
    assert.match(
      validateCreateInvestigationInput({
        title: "Valid Case Title",
        description: "no",
        category: "Fraud",
        reportedLossAmount: "",
        reportedLossCurrency: "USD",
      }) ?? "",
      /Description/,
    );
  });

  it("validates decimal loss amounts and required currency", () => {
    assert.match(
      validateCreateInvestigationInput({
        title: "Valid Case Title",
        description: "Valid description here",
        category: "Fraud",
        reportedLossAmount: "-5",
        reportedLossCurrency: "USD",
      }) ?? "",
      /decimal/,
    );
    assert.match(
      validateCreateInvestigationInput({
        title: "Valid Case Title",
        description: "Valid description here",
        category: "Fraud",
        reportedLossAmount: "100.25",
        reportedLossCurrency: "",
      }) ?? "",
      /Currency/,
    );
    assert.equal(
      validateCreateInvestigationInput({
        title: "Valid Case Title",
        description: "Valid description here",
        category: "Fraud",
        reportedLossAmount: "100.2500",
        reportedLossCurrency: "USD",
      }),
      null,
    );
  });

  it("formats loss amounts safely without inventing values", () => {
    assert.equal(formatLossAmount(null, "USD"), null);
    assert.equal(formatLossAmount("125.5000", "USD"), "125.5000 USD");
    assert.equal(formatLossAmount("125.5000", null), "125.5000");
  });
});
