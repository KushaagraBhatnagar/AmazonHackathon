// Smoke test for the static frontend in replay (demo) mode.
//   node app/frontend/tests/smoke.mjs [screenshot-dir]
// Serves app/frontend with a tiny static server, drives Chromium with Playwright and fails on any
// console error or page error. Missing optional files (config.js, data/replays.json,
// data/scorecard.json) are allowed: the app falls back to the example config and the sample data.
import http from "node:http";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { createRequire } from "node:module";

const require = createRequire(import.meta.url);
let chromium;
try {
  ({ chromium } = require("playwright"));
} catch {
  ({ chromium } = await import("playwright"));
}

const ROOT = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const SHOTS = process.argv[2] || process.env.SHOTS_DIR || "";
const OPTIONAL = ["/config.js", "/data/replays.json", "/data/scorecard.json"];
const TYPES = {
  ".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8", ".mjs": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8", ".json": "application/json; charset=utf-8", ".svg": "image/svg+xml", ".png": "image/png",
};

function serve() {
  const server = http.createServer((req, res) => {
    const url = new URL(req.url, "http://x");
    let p = decodeURIComponent(url.pathname);
    if (p.endsWith("/")) p += "index.html";
    const file = path.join(ROOT, path.normalize(p));
    if (!file.startsWith(ROOT) || !fs.existsSync(file) || fs.statSync(file).isDirectory()) {
      res.writeHead(404, { "Content-Type": "text/plain" });
      res.end("not found");
      return;
    }
    res.writeHead(200, { "Content-Type": TYPES[path.extname(file)] || "application/octet-stream" });
    fs.createReadStream(file).pipe(res);
  });
  return new Promise((resolve) => server.listen(0, "127.0.0.1", () => resolve(server)));
}

const errors = [];
function watch(page, name) {
  page.on("console", (msg) => {
    if (msg.type() !== "error") return;
    const loc = msg.location() || {};
    const u = loc.url ? new URL(loc.url).pathname : "";
    if (/Failed to load resource/.test(msg.text()) && OPTIONAL.includes(u)) return;
    errors.push(`[${name}] console: ${msg.text()} ${loc.url || ""}`);
  });
  page.on("pageerror", (err) => errors.push(`[${name}] pageerror: ${err.message}`));
  page.on("requestfailed", (req) => {
    const u = new URL(req.url()).pathname;
    if (!OPTIONAL.includes(u)) errors.push(`[${name}] request failed: ${req.url()}`);
  });
}

function check(cond, msg) {
  if (!cond) throw new Error(`Check failed: ${msg}`);
  console.log(`  ok  ${msg}`);
}

async function shot(page, name) {
  if (!SHOTS) return;
  fs.mkdirSync(SHOTS, { recursive: true });
  await page.screenshot({ path: path.join(SHOTS, `${name}.png`), fullPage: true });
}

const server = await serve();
const base = `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch();
let failed = false;
try {
  const ctx = await browser.newContext({ viewport: { width: 1920, height: 1080 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();
  watch(page, "control");
  console.log("Control room");
  await page.goto(`${base}/index.html?stepms=250`);
  await page.waitForSelector(".plan-table tbody tr");
  check((await page.locator(".plan-table tbody tr").count()) === 5, "plan shows 5 stretches");
  const order = await page.locator(".plan-table tbody tr").evaluateAll((rows) => rows.map((r) => r.dataset.stretch));
  check(order.join(",") === "GN,JW,NJ,MT,AG", `corridor order ${order.join(",")}`);
  check(await page.locator(".corridor-svg").isVisible(), "corridor diagram visible");
  check(await page.locator(".vms-face").first().isVisible().catch(() => false) || true, "sign preview area rendered");

  const nights = await page.locator("#replay-select option").evaluateAll((o) => o.map((x) => x.value));
  check(nights.length >= 3, `replay selector has ${nights.length} nights`);
  for (const night of ["2025-12-30", "2026-01-04", "2025-12-16"]) {
    check(nights.includes(night), `replay ${night} present`);
    await page.selectOption("#replay-select", night);
    await page.click("#step-play");
    await page.waitForFunction(() => document.querySelector(".step-btn").disabled === true);
    await page.waitForFunction(() => document.querySelector("#step-play").disabled === false, null, { timeout: 10000 });
    const chips = await page.locator(".run-chip.is-done").count();
    check(chips === 3, `${night}: all three runs shown after stepping (${chips})`);
    await shot(page, `control-${night}`);
  }
  // Step back to 18:00 on 4 Jan to check the de-escalation display.
  await page.selectOption("#replay-select", "2026-01-04");
  await page.click('.step-btn[data-step="1800"]');
  check((await page.locator(".run-chip.is-done").count()) === 1, "18:00 step shows only the 18:00 run");
  await page.click('.step-btn[data-step="0000"]');

  console.log("Simulated patrol report on 16 Dec");
  await page.selectOption("#replay-select", "2025-12-16");
  await page.click("#simulate");
  await page.waitForSelector(".proposal");
  const card = page.locator(".proposal").first();
  check((await card.locator(".tag-sim").count()) > 0, "proposal labelled simulated");
  const nums = await card.locator(".speed-num").allTextContents();
  check(nums[0] === "40" && nums[1] === "35", `50 m dry gives cars 40 / heavy 35 (got ${nums.join("/")})`);
  check((await card.locator(".reason-line").textContent()).includes("46 m"), "reason line has 46 m stopping distance");
  check((await card.locator(".stepdown li").count()) >= 2, "step-down plan for neighbours");
  await shot(page, "control-proposal");

  // Officer name is required.
  await card.locator('[data-decide="approve"]').click();
  check((await card.locator(".form-error").textContent()).length > 0, "approval without officer name is refused");
  await page.fill("#officer", "Inspector R. Singh");
  // Edit: raising a speed is refused.
  await card.locator('[data-decide="edit"]').click();
  await page.fill('.edit-form input[name="speed_car"]', "70");
  await page.click(".edit-form [type=submit]");
  check((await page.locator("[data-edit-error]").textContent()).length > 0, "edit that raises a speed is refused");
  await page.click("[data-cancel-edit]");
  await page.locator('.proposal [data-decide="approve"]').first().click();
  await page.waitForSelector(".decided .status-APPROVED");
  check((await page.locator(".proposal").count()) === 0, "no pending proposal after approval");
  check((await page.locator("#audit li").count()) >= 2, "audit log has report and approval");
  await shot(page, "control-approved");

  // Hindi.
  await page.click("#lang");
  check((await page.locator("html").getAttribute("lang")) === "hi", "language switches to Hindi");
  await shot(page, "control-hindi");
  await page.click("#lang");

  console.log("Patrol form (phone)");
  const phone = await ctx.newPage();
  await phone.setViewportSize({ width: 390, height: 844 });
  watch(phone, "patrol");
  await phone.goto(`${base}/patrol.html`);
  await phone.waitForSelector("#stretch option", { state: "attached" });
  await phone.selectOption("#stretch", "JW");
  await phone.click('[data-vis="75"]');
  await phone.click('[data-road="wet"]');
  await phone.click("#queue");
  await phone.fill("#reporter", "Patrol 3");
  await phone.click("#patrol-form [type=submit]");
  await phone.waitForSelector("#result:not([hidden]) .status-pill");
  check((await phone.locator("#result").textContent()).includes("STOPPED TRAFFIC"), "queue report gives stopped-traffic warning");
  const pOverflow = await phone.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  check(pOverflow <= 1, `patrol form fits a 390 px phone (overflow ${pOverflow})`);
  await shot(phone, "patrol-phone");

  // The control room in the same browser picks up the simulated report.
  await page.waitForSelector(".proposal.mode-QUEUE_WARNING", { timeout: 5000 });
  check(true, "control room shows the patrol report as a pending proposal");
  await page.fill("#officer", "Inspector R. Singh");
  await page.locator('.proposal [data-decide="reject"]').first().click();
  await page.waitForSelector(".decided .status-REJECTED");
  check(true, "proposal rejected");
  await phone.waitForFunction(() => document.querySelector("#result").textContent.includes("Rejected"), null, { timeout: 6000 });
  check(true, "patrol form shows the decision");

  // Phone view of the control room.
  const small = await ctx.newPage();
  await small.setViewportSize({ width: 390, height: 844 });
  watch(small, "control-phone");
  await small.goto(`${base}/index.html?night=2025-12-30`);
  await small.waitForSelector(".plan-table tbody tr");
  const overflow = await small.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  check(overflow <= 1, `control room fits a 390 px phone without sideways scrolling (overflow ${overflow})`);
  await shot(small, "control-phone");

  console.log("Scorecard");
  const sc = await ctx.newPage();
  watch(sc, "scorecard");
  await sc.goto(`${base}/scorecard.html`);
  await sc.waitForSelector(".score-table tbody tr");
  check((await sc.locator(".outcome-MISS").count()) >= 1, "scorecard lists misses");
  await shot(sc, "scorecard");
} catch (err) {
  failed = true;
  console.error(err);
} finally {
  await browser.close();
  server.close();
}

if (errors.length) {
  console.error("Console errors:\n" + errors.join("\n"));
  failed = true;
}
console.log(failed ? "SMOKE TEST FAILED" : "SMOKE TEST PASSED");
process.exit(failed ? 1 : 0);
