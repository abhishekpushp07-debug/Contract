// R37 observation: read one tender's lot deadlines from the local archive API, search card and detail page.
// Local origin only (every other request is aborted); prints JSON; never edits the app.
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const base = process.argv[2];
const origin = new URL(base).origin;
const tender = process.argv[3];
const plan = JSON.parse(process.argv[4]); // [{lot, query}]

const browser = await chromium.launch();
const page = await (await browser.newContext()).newPage();
page.setDefaultTimeout(20000);
await page.route("**/*", r => (r.request().url().startsWith(origin + "/") ? r.continue() : r.abort()));

const out = {};
for (const { lot, query } of plan) {
  const res = await page.request.get(`${base}/api/v1/tenders/${tender}?` + new URLSearchParams({ lot }));
  const api = await res.json();
  await page.goto(base + "/", { waitUntil: "networkidle" });
  const box = page.getByLabel("Search tenders", { exact: true });
  await box.fill(query);
  await box.press("Enter");
  await page.waitForFunction(id => document.querySelector(`[data-tender-id="${id}"]`), tender);
  await page.waitForTimeout(300);
  const card = await page.locator(`[data-tender-id="${tender}"]`).first().evaluate(e => e.outerHTML);
  await page.goto(`${base}/?` + new URLSearchParams({ tender, lot }), { waitUntil: "networkidle" });
  await page.waitForSelector(".lot-content");
  const detail = (await page.locator(".lot-switch").first().evaluate(e => e.outerHTML)) +
                 (await page.locator(".lot-content").first().evaluate(e => e.outerHTML));
  const history = await page.locator(".timeline .change").evaluateAll(rows => rows.map(r =>
    [...r.querySelectorAll("time")].map(t => ({ label: t.querySelector("span")?.textContent.trim(),
                                               datetime: t.getAttribute("datetime"), text: t.textContent.trim() }))));
  out[lot] = { status: res.status(), api: { id: api.id, lots: api.lots.map(l => ({ id: l.id, deadline: l.deadline })) },
               changes: api.lots[0].changes.map(c => [c.from, c.to]), card, detail, history };
}
await browser.close();
console.log(JSON.stringify(out));
