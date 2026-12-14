// R38 observation: read withdrawn/cancelled archive records via the local API, search and detail page.
// Local origin only (every other request is aborted); prints JSON; never edits the app.
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const base = process.argv[2];
const origin = new URL(base).origin;
const plan = JSON.parse(process.argv[3]); // [{tender, lot, query}]

const browser = await chromium.launch();
const page = await (await browser.newContext()).newPage();
page.setDefaultTimeout(20000);
await page.route("**/*", r => (r.request().url().startsWith(origin + "/") ? r.continue() : r.abort()));

const out = {};
for (const { tender, lot, query } of plan) {
  const api = await (await page.request.get(`${base}/api/v1/tenders/${tender}?` + new URLSearchParams({ lot }))).json();
  const hits = {};
  for (const extra of ["", "&lotStatus=unmarked"]) {
    const r = await (await page.request.get(`${base}/api/v1/tenders?q=${encodeURIComponent(query)}${extra}`)).json();
    hits[extra || "default"] = r.items.map(t => t.id).includes(tender);
  }
  await page.goto(`${base}/?` + new URLSearchParams({ tender, lot }), { waitUntil: "networkidle" });
  await page.waitForSelector(".lot-content");
  const text = await page.locator(".lot-content").first().innerText();
  const card = await page.locator("dialog, main").first().innerText();
  out[tender] = { lots: (api.lots || []).map(l => [l.id, l.status ?? null, l.deadline ?? null]), hits,
                  detail: text, page: card.slice(0, 4000) };
}
await browser.close();
console.log(JSON.stringify(out));
