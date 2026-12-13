// Unit tests for i18n module (pure functions, no DOM).
// Run with: node --test tests/unit/*.test.mjs
import { describe, test } from "node:test";
import assert from "node:assert/strict";

// Import via relative path (no alias resolution in node --test)
import { pageCopy, renderErrorMessage, renderStatus } from "../../lib/i18n.ts";
import { isReport, isShareEnvelope } from "../../lib/guards.ts";
import { reportCopy } from "../../lib/report-copy.ts";

describe("pageCopy", () => {
  test("has both languages", () => {
    assert.ok(pageCopy.en);
    assert.ok(pageCopy.id);
  });

  test("hero eyebrow has no em dash", () => {
    assert.ok(!pageCopy.en.hero.eyebrow.includes("—"));
    assert.ok(!pageCopy.id.hero.eyebrow.includes("—"));
  });

  test("error.evmNotSupported is defined", () => {
    assert.ok(pageCopy.en.error.evmNotSupported);
    assert.ok(pageCopy.id.error.evmNotSupported);
  });

  test("share.unexpected is defined", () => {
    assert.ok(pageCopy.en.share.unexpected);
    assert.ok(pageCopy.id.share.unexpected);
  });

  test("form.wakingHint is defined in both languages, no em dash", () => {
    assert.ok(pageCopy.en.form.wakingHint);
    assert.ok(pageCopy.id.form.wakingHint);
    assert.ok(!pageCopy.en.form.wakingHint.includes("—"));
    assert.ok(!pageCopy.id.form.wakingHint.includes("—"));
  });

  test("status.starting is defined and renders while the wake gate runs", () => {
    assert.ok(pageCopy.en.status.starting);
    assert.ok(pageCopy.id.status.starting);
    assert.equal(
      renderStatus(pageCopy.en, { kind: "starting" }),
      pageCopy.en.status.starting,
    );
    assert.equal(
      renderStatus(pageCopy.id, { kind: "starting" }),
      pageCopy.id.status.starting,
    );
  });

  test("error.waking is defined and renders for the waking fallback", () => {
    assert.ok(pageCopy.en.error.waking);
    assert.ok(pageCopy.id.error.waking);
    assert.equal(
      renderErrorMessage(pageCopy.en, { fallback: "waking" }),
      pageCopy.en.error.waking,
    );
    assert.equal(
      renderErrorMessage(pageCopy.id, { fallback: "waking" }),
      pageCopy.id.error.waking,
    );
  });

  test("reportCopy partialNote includes pct and missing, no em dash", () => {
    const en = reportCopy.en.risk.partialNote(15, "Drift");
    const id = reportCopy.id.risk.partialNote(15, "Drift");
    assert.ok(en.includes("15%") && en.includes("Drift"));
    assert.ok(id.includes("15%") && id.includes("Drift"));
    assert.ok(!en.includes("—") && !id.includes("—"));
  });
});

describe("renderErrorMessage", () => {
  test("maps EVM_NOT_SUPPORTED to localized text", () => {
    const err = { code: "EVM_NOT_SUPPORTED", fallback: "evmNotSupported" };
    assert.equal(renderErrorMessage(pageCopy.en, err), pageCopy.en.error.evmNotSupported);
    assert.equal(renderErrorMessage(pageCopy.id, err), pageCopy.id.error.evmNotSupported);
  });

  test("maps SHARE_NOT_FOUND to share.unexpected", () => {
    const err = { code: "SHARE_NOT_FOUND", fallback: "unexpected" };
    assert.equal(renderErrorMessage(pageCopy.en, err), pageCopy.en.share.unexpected);
  });

  test("uses server detail when present", () => {
    const err = { code: "UNKNOWN_CODE", detail: "Server says something", fallback: "unexpected" };
    assert.equal(renderErrorMessage(pageCopy.en, err), "Server says something");
  });

  test("fallback to network for network error", () => {
    const err = { fallback: "network" };
    assert.equal(renderErrorMessage(pageCopy.en, err), pageCopy.en.error.network);
  });

  test("maps CHAIN_REQUIRED, CHAIN_UNSUPPORTED, RATE_LIMITED, DEVICE_REQUIRED", () => {
    const cases = [
      ["CHAIN_REQUIRED", "chainRequired"],
      ["CHAIN_UNSUPPORTED", "chainUnsupported"],
      ["RATE_LIMITED", "rateLimited"],
      ["DEVICE_REQUIRED", "deviceRequired"],
    ];
    for (const [code, key] of cases) {
      const err = { code, fallback: "requestFailed", httpStatus: 400 };
      assert.equal(renderErrorMessage(pageCopy.en, err), pageCopy.en.error[key], code);
      assert.equal(renderErrorMessage(pageCopy.id, err), pageCopy.id.error[key], code);
    }
  });
});

describe("guards", () => {
  test("isReport rejects null", () => {
    assert.equal(isReport(null), false);
  });

  test("isReport rejects array", () => {
    assert.equal(isReport([]), false);
  });

  test("isReport accepts valid report", () => {
    const valid = {
      modules: { pool: "ok", security: "ok" },
      pool: { address: "test", dex: "Raydium", reserve_usd: "100", price_usd: "0.01" },
      security: { mint_authority_present: true, freeze_authority_present: false, lp_status: "locked", lp_pct_locked: "50" },
    };
    assert.equal(isReport(valid), true);
  });

  test("isReport accepts EVM security fields", () => {
    const valid = {
      modules: { pool: "ok", security: "ok" },
      pool: null,
      security: {
        lp_status: "unknown",
        lp_pct_locked: null,
        mint_authority_present: null,
        freeze_authority_present: null,
        transfer_pausable: true,
        is_blacklisted: false,
        cannot_sell_all: true,
        slippage_modifiable: false,
      },
    };
    assert.equal(isReport(valid), true);
  });

  test("isReport accepts risk without index_min/index_max fields", () => {
    const valid = {
      modules: { pool: "ok" },
      pool: null,
      security: null,
      risk: {
        risk_index: "42.5",
        band: "moderate",
        confidence_grade: "high",
        confidence: "0.8",
        components: [],
        penalties: [],
      },
    };
    assert.equal(isReport(valid), true);
  });

  test("isShareEnvelope rejects missing result", () => {
    assert.equal(isShareEnvelope({ scan_id: "x", mint: "y" }), false);
  });

  test("isShareEnvelope accepts valid envelope", () => {
    const valid = {
      scan_id: "s1",
      mint: "So11111111111111111111111111111111111111112",
      result: {
        modules: { pool: "ok" },
        pool: { address: "test", dex: "Raydium", reserve_usd: "100", price_usd: "0.01" },
        security: { mint_authority_present: true, freeze_authority_present: false, lp_status: "locked", lp_pct_locked: "50" },
      },
    };
    assert.equal(isShareEnvelope(valid), true);
  });
});