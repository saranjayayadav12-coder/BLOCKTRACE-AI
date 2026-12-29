import assert from "node:assert/strict";
import { describe, it } from "node:test";
import {
  DEFAULT_POST_LOGIN_PATH,
  getSafeRedirectPath,
  hasClientPermission,
  validateLoginInput,
} from "./auth-helpers.ts";

describe("auth helpers", () => {
  it("allows safe relative internal redirect targets", () => {
    assert.equal(getSafeRedirectPath("/investigations"), "/investigations");
    assert.equal(getSafeRedirectPath("/investigations/new"), "/investigations/new");
    assert.equal(getSafeRedirectPath("/admin"), "/admin");
  });

  it("blocks open redirects, schemes, backslashes, and /login loops", () => {
    assert.equal(getSafeRedirectPath(null), DEFAULT_POST_LOGIN_PATH);
    assert.equal(getSafeRedirectPath(""), DEFAULT_POST_LOGIN_PATH);
    assert.equal(getSafeRedirectPath("https://evil.example"), DEFAULT_POST_LOGIN_PATH);
    assert.equal(getSafeRedirectPath("//evil.example"), DEFAULT_POST_LOGIN_PATH);
    assert.equal(getSafeRedirectPath("/\\evil.example"), DEFAULT_POST_LOGIN_PATH);
    assert.equal(getSafeRedirectPath("/javascript:alert(1)"), DEFAULT_POST_LOGIN_PATH);
    assert.equal(getSafeRedirectPath("/login"), DEFAULT_POST_LOGIN_PATH);
    assert.equal(getSafeRedirectPath("/login?next=/admin"), DEFAULT_POST_LOGIN_PATH);
  });

  it("checks permissions cleanly without inventing grants", () => {
    assert.equal(hasClientPermission(["admin:access"], "admin:access"), true);
    assert.equal(hasClientPermission(["investigations:read"], "admin:access"), false);
    assert.equal(hasClientPermission([], "admin:access"), false);
  });

  it("validates login form inputs before submission", () => {
    assert.equal(validateLoginInput("", "secret"), "Enter a valid email address.");
    assert.equal(validateLoginInput("invalid", "secret"), "Enter a valid email address.");
    assert.equal(validateLoginInput("user@agency.example", ""), "Enter your password.");
    assert.equal(validateLoginInput("user@agency.example", "StrongPassword!123"), null);
  });
});
