// R40.17 observation: read lot 02 of the synthetic-replica tender from the served website and its API on one origin.
// Local origin only (every other request is aborted); prints JSON; never edits the app.
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const base = process.argv[2];
const origin = new URL(base).origin;

const browser = await chromium.launch();
const page = await (await browser.newContext()).newPage();
page.setDefaultTimeout(20000);
await page.route("**/*", r => (r.request().url().startsWith(origin + "/") ? r.continue() : r.abort()));
await page.goto(base + "/", { waitUntil: "networkidle" });
const box = page.getByLabel("Search tenders", { exact: true });
await box.fill("Saharsa museum");
await box.press("Enter");
await page.waitForFunction(() => !/Searching/.test(document.querySelector(".results h2")?.textContent || "Searching"));
await page.waitForTimeout(400);
const heading = (await page.locator(".results h2").first().textContent()).trim();
const text = await page.locator(".results").innerText();
const reply = await page.request.get(base + "/api/v1/tenders/bsbccl-nit04-2026");
const api = await reply.json();
const lot = api.lots.find(l => l.id === "02");
const headers = reply.headers();
console.log(JSON.stringify({
  heading,
  site: { june22: /22 Jun|June 22|2026-06-22/.test(text), june15: /15 Jun|June 15|2026-06-15/.test(text),
          edition: /edition|snapshot|revision/i.test(text) },
  api: { deadline: lot.deadline, changes: lot.changes.length,
         edition_fields: Object.keys(api).concat(Object.keys(lot)).filter(k => /edition|snapshot|revision|version/i.test(k)),
         edition_headers: Object.keys(headers).filter(k => /edition|snapshot|revision|version/i.test(k)) },
}));
await browser.close();
