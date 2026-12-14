// R04 group 4: drive the local archive with Playwright and print JSON traces. Local origin only; synthetic inputs.
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");

const base = process.argv[2];
const wanted = (process.argv[3] || "all").split(",");
const origin = new URL(base).origin;
const BUYER = "Bihar State Building Construction Corporation Ltd.";

async function fresh(browser) {
  const ctx = await browser.newContext();
  const page = await ctx.newPage();
  page.setDefaultTimeout(15000);
  await page.route("**/*", r => r.request().url().startsWith(origin + "/") ? r.continue() : r.abort());
  return { ctx, page };
}

const visibleIds = page => page.locator("[data-tender-id]").evaluateAll(n => n.map(e => e.dataset.tenderId));

async function apiIds(page, query) {
  const res = await page.request.get(base + "/api/v1/tenders?" + new URLSearchParams({ q: query }));
  return (await res.json()).items.map(i => i.id);
}

async function showing(page, ids) {
  await page.waitForFunction(want => JSON.stringify([...document.querySelectorAll("[data-tender-id]")]
    .map(e => e.dataset.tenderId)) === JSON.stringify(want), ids);
}

async function snapshot(page) {
  return { url: page.url(), input: await page.getByLabel("Search tenders", { exact: true }).inputValue(),
    ids: await visibleIds(page) };
}

async function search(page, query) {
  const box = page.getByLabel("Search tenders", { exact: true });
  await box.fill(query);
  await box.press("Enter");
}

async function historyBack(browser, query, nth) {
  const { ctx, page } = await fresh(browser);
  await page.goto(base + "/", { waitUntil: "networkidle" });
  const expected = await apiIds(page, query);
  await search(page, query);
  await showing(page, expected);
  const before = await snapshot(page);
  const index = Math.min(nth, expected.length) - 1;
  await page.locator("[data-tender-id] .open-card").nth(index).click();
  const detail = page.locator("dialog.detail-dialog[open]");
  await detail.waitFor();
  const detailUrl = page.url();
  await page.goBack();
  await detail.waitFor({ state: "detached" });
  await showing(page, expected);
  const after = await snapshot(page);
  await ctx.close();
  return { query, nth, matches: expected.length, opened: index + 1, openedId: expected[index], detailUrl, before, after };
}

async function scopeReload(browser, national) {
  const { ctx, page } = await fresh(browser);
  await page.goto(base + "/", { waitUntil: "networkidle" });
  await page.getByRole("button", { name: "Department", exact: true }).click();
  const picker = page.getByRole("dialog", { name: "Choose department" });
  await picker.getByLabel("Search department names").fill("Bihar State Building");
  await picker.getByRole("button", { name: BUYER, exact: true }).click();
  await page.waitForFunction(b => new URLSearchParams(location.search).get("buyer") === b, BUYER);
  if (national) {
    await page.locator("fieldset.scope label", { hasText: "National" }).click();
    await page.waitForFunction(() => new URLSearchParams(location.search).get("scope") === "national");
  }
  const beforeReload = page.url();
  await page.reload({ waitUntil: "networkidle" });
  let hydrated = true;
  try {
    await page.waitForFunction(([n, b]) => document.querySelector("input[name=scope][value=national]").checked === n &&
      document.querySelector("#buyer-value").textContent.trim() === b, [national, BUYER], { timeout: 8000 });
  } catch { hydrated = false; }
  const controls = {
    national: await page.locator("input[name=scope][value=national]").isChecked(),
    department: (await page.locator("#buyer-value").textContent()).trim(),
  };
  const url = page.url();
  await ctx.close();
  return { national, beforeReload, url, controls, settled: hydrated };
}

async function stalledRetry(browser, stall) {
  const { ctx, page } = await fresh(browser);
  await page.goto(base + "/", { waitUntil: "networkidle" });
  let held = null, calls = 0, late = "not-sent";
  await page.route(/\/api\/v1\/tenders\?/, async route => {
    calls += 1;
    if (stall && calls === 1) { held = route; return; }
    const response = await route.fetch();
    const json = await response.json();
    if (stall) json.items = json.items.slice(0, 1).map(i => ({ ...i, id: "r04-retry-payload" }));
    await route.fulfill({ response, json });
  });
  const query = "construction";
  const real = await apiIds(page, query);
  await search(page, query);
  let retryOffered = false;
  if (stall) {
    const again = page.getByRole("button", { name: "Try again" });
    await again.waitFor({ timeout: 45000 });
    retryOffered = true;
    await again.click();
    await showing(page, ["r04-retry-payload"]);
    try {
      const response = await held.fetch();
      const json = await response.json();
      json.items = json.items.slice(0, 1).map(i => ({ ...i, id: "r04-late-original" }));
      await held.fulfill({ response, json });
      late = "fulfilled";
    } catch { late = "request-closed"; }
    await page.waitForTimeout(1000);
  } else {
    await showing(page, real);
  }
  const rendered = await visibleIds(page);
  await ctx.close();
  return { stall, calls, retryOffered, rendered, late, real };
}

async function biharFallback(browser, id, path) {
  const { ctx, page } = await fresh(browser);
  await page.goto(base + path + "?tender=" + encodeURIComponent(id), { waitUntil: "load" });
  const detail = page.locator("dialog.detail-dialog[open]");
  await detail.waitFor();
  await page.waitForFunction(() => !/Loading tender/.test(document.querySelector("dialog.detail-dialog[open]").textContent));
  const alert = (await detail.getByRole("alert").count()) ? (await detail.getByRole("alert").innerText()).trim() : "";
  const buttons = await detail.locator("button").evaluateAll(b => b.map(x => x.getAttribute("aria-label") || x.textContent.trim()));
  const opened = page.url();
  await detail.getByRole("button", { name: "Close" }).first().click();
  await detail.waitFor({ state: "detached" });
  const after = { url: page.url(), ids: await visibleIds(page) };
  await ctx.close();
  return { id, path, opened, alert, buttons, after };
}

async function reportFailure(browser, intercept) {
  const { ctx, page } = await fresh(browser);
  if (intercept) {
    await page.route(/\/api\/v1\/reports/, r => r.fulfill({ status: 503,
      json: { error: "Report storage is unavailable", code: "EROFS" } }));
  }
  await page.goto(base + "/", { waitUntil: "networkidle" });
  const reportStatus = await page.evaluate(async () => (await fetch("/api/v1/reports", { method: "POST",
    headers: { "content-type": "application/json" }, body: JSON.stringify({ body: "synthetic report" }) })).status);
  const query = "निर्माण";
  const expected = await apiIds(page, query);
  await search(page, query);
  await showing(page, expected);
  await page.locator("[data-tender-id] .open-card").first().click();
  const detail = page.locator("dialog.detail-dialog[open]");
  await detail.waitFor();
  await page.waitForFunction(() => !/Loading tender/.test(document.querySelector("dialog.detail-dialog[open]").textContent));
  const detailAlert = await detail.getByRole("alert").count();
  const heading = (await detail.locator("h2").first().textContent() || "").trim();
  await ctx.close();
  return { intercept, reportStatus, searchIds: expected, detailOpened: detailAlert === 0, heading: heading.slice(0, 80) };
}

const scenarios = {
  history: async b => ({
    A: await historyBack(b, "construction", 2),
    B: await historyBack(b, "सड़क निर्माण", 2),
    B2: await historyBack(b, "निर्माण", 2),
    A2: await historyBack(b, "construction", 2),
  }),
  scope: async b => ({ A: await scopeReload(b, false), B: await scopeReload(b, true), A2: await scopeReload(b, false) }),
  stall: async b => ({ A: await stalledRetry(b, false), B: await stalledRetry(b, true), A2: await stalledRetry(b, false) }),
  fallback: async b => ({
    A: await biharFallback(b, "bsbccl-nit43-2026", "/worksites/in-br"),
    B: await biharFallback(b, "bsbccl-nit99-2026", "/worksites/in-br"),
    B2: await biharFallback(b, "bsbccl-nit99-2026", "/"),
    A2: await biharFallback(b, "bsbccl-nit43-2026", "/worksites/in-br"),
  }),
  report: async b => ({ A: await reportFailure(b, false), B: await reportFailure(b, true), A2: await reportFailure(b, false) }),
};

const browser = await chromium.launch();
const out = {};
try {
  for (const [name, run] of Object.entries(scenarios)) {
    if (wanted.includes("all") || wanted.includes(name)) out[name] = await run(browser);
  }
} finally {
  await browser.close();
}
console.log(JSON.stringify(out));
