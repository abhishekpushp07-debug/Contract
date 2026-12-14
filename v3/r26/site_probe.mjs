// R26 observation: query the local archive API and page by reference. Local origin only; prints JSON.
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const base = process.argv[2];
const origin = new URL(base).origin;
const queries = JSON.parse(process.argv[3]);
const pageQuery = process.argv[4];

const browser = await chromium.launch();
const ctx = await browser.newContext();
const page = await ctx.newPage();
page.setDefaultTimeout(20000);
await page.route("**/*", r => (r.request().url().startsWith(origin + "/") ? r.continue() : r.abort()));

const api = {};
for (const q of queries) {
  const res = await page.request.get(base + "/api/v1/tenders?" + new URLSearchParams({ q }));
  const body = await res.json();
  api[q] = { status: res.status(), ids: (body.items || []).map(i => i.id),
             refs: (body.items || []).map(i => i.reference) };
}
const district = {};
for (const [label, params] of [["Darbhanga", { state: "Bihar", district: "Darbhanga" }],
                               ["DarbhangaHouseText", { q: "Darbhanga House" }]]) {
  const res = await page.request.get(base + "/api/v1/tenders?" + new URLSearchParams(params));
  const body = await res.json();
  district[label] = { status: res.status(), ids: (body.items || []).map(i => i.id) };
}

await page.goto(base + "/", { waitUntil: "networkidle" });
const box = page.getByLabel("Search tenders", { exact: true });
await box.fill(pageQuery);
await box.press("Enter");
await page.waitForFunction(() => document.querySelectorAll("[data-tender-id]").length > 0);
await page.waitForTimeout(500);
const cards = await page.locator("[data-tender-id]").evaluateAll(n => n.map(e => ({
  id: e.dataset.tenderId, text: e.innerText })));
await browser.close();
console.log(JSON.stringify({ api, district, page: { query: pageQuery, ids: cards.map(c => c.id),
  text: cards.map(c => c.text).join("\n") } }));
