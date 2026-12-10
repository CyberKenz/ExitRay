// WCAG audit via axe-core + Playwright. Run: npm run a11y
// Audits the idle page and a fully rendered report (API mocked) so the risk
// card and UNKNOWN states are covered. Fails on critical/serious violations.
import { chromium } from "playwright";
import { AxeBuilder } from "@axe-core/playwright";

const URL = process.env.AUDIT_URL ?? "http://localhost:3000";
const BLOCKING = new Set(["critical", "serious"]);
const MINT = "So11111111111111111111111111111111111111112";

// Fixture shaped exactly like GET /v1/tokens/{mint}/report. Includes a null
// component score and a null mint authority so UNKNOWN rendering is audited.
const REPORT_FIXTURE = {
  modules: { pool: "ok", security: "unknown", holders: "ok" },
  pool: {
    address: MINT,
    dex: "Raydium",
    reserve_usd: "1425000.5",
    price_usd: "0.00042",
  },
  security: {
    mint_authority_present: null,
    freeze_authority_present: false,
    lp_status: "locked",
    lp_pct_locked: "87.5",
  },
  meta: { mint: MINT, generated_at: "2026-12-09T03:00:00Z", depth: "deep" },
  pool_count: 1,
  risk: {
    risk_index: "42.5",
    band: "moderate",
    confidence: "0.8",
    confidence_grade: "high",
    components: [
      { name: "concentration", score: "61.2", weight: "0.25", weighted_score: "15.3", reason: null },
      { name: "liquidity_fragility", score: null, weight: "0.3", weighted_score: null, reason: "pool or liquidity unknown" },
      { name: "launch_cohort", score: "30", weight: "0.2", weighted_score: "6", reason: null },
      { name: "security", score: "0", weight: "0.15", weighted_score: "0", reason: null },
      { name: "drift", score: "50", weight: "0.1", weighted_score: "5", reason: "no history (baseline)" },
    ],
    penalties: [
      { reason: "holders unknown", penalty: "0.25" },
      { reason: "drift history unknown", penalty: "0.05" },
    ],
  },
};

const browser = await chromium.launch();
const context = await browser.newContext({
  viewport: { width: 390, height: 844 },
  // Cards fade in via the `rise` animation. Auditing mid-fade mixes text with
  // the background and reports false contrast failures; reduced motion renders
  // the settled state immediately.
  reducedMotion: "reduce",
});
const page = await context.newPage();

let blockingTotal = 0;

async function audit(label) {
  const results = await new AxeBuilder({ page })
    .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "best-practice"])
    .analyze();

  for (const v of results.violations) {
    console.log(`[${v.impact}] ${label}: ${v.id}: ${v.help} (${v.nodes.length} nodes)`);
    for (const n of v.nodes.slice(0, 3)) console.log(`   ${n.target.join(" ")}`);
  }

  const blocking = results.violations.filter((v) => BLOCKING.has(v.impact));
  blockingTotal += blocking.length;
  console.log(
    `${label}: ${results.violations.length} violations ` +
      `(${blocking.length} critical/serious), ${results.passes.length} rules passed.`,
  );
}

await page.goto(URL, { waitUntil: "networkidle" });
await audit("idle");

await page.route("**/v1/tokens/*/report", (route) =>
  route.fulfill({
    status: 200,
    contentType: "application/json",
    body: JSON.stringify(REPORT_FIXTURE),
  }),
);
await page.fill("#mint", MINT);
await page.click("button.shiny-btn");
await page.waitForSelector("#card-risk");

const riskCard = page.locator('section[aria-labelledby="card-risk"]');
await riskCard.waitFor();

const riskText = await riskCard.innerText();
for (const expected of ["Risk Index", "Moderate", "42.5", "80%"]) {
  if (!riskText.toLowerCase().includes(expected.toLowerCase())) {
    throw new Error(`Risk card missing expected text: ${expected}\n${riskText}`);
  }
}
const unknownScores = await riskCard.locator(".risk-item-unknown").count();
if (unknownScores < 1) {
  throw new Error("Risk card did not render UNKNOWN for a null component score");
}
const authorityUnknown = await page
  .locator('section[aria-labelledby="card-security"] .unknown-tag')
  .count();
if (authorityUnknown < 1) {
  throw new Error("Security card did not render UNKNOWN for a null mint authority");
}

await audit("report");
await page.screenshot({ path: "artifacts/report-mobile.png", fullPage: true });
await context.close();
await browser.close();

if (blockingTotal > 0) {
  console.error("WCAG gate FAILED: fix critical/serious violations above.");
  process.exit(1);
}
console.log("WCAG gate passed: no critical/serious violations (idle + report).");
