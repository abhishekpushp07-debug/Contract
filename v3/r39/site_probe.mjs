// R39.01 observation: list the visible actions of the archive search shell for a matching and a zero-match query.
// Local origin only (every other request is aborted); prints JSON; never edits the app.
import { createRequire } from "node:module";

const { chromium } = createRequire(import.meta.url)("playwright");
const base = process.argv[2];
const origin = new URL(base).origin;
const queries = JSON.parse(process.argv[3]);

const browser = await chromium.launch();
const page = await (await browser.newContext()).newPage();
page.setDefaultTimeout(20000);
await page.route("**/*", r => (r.request().url().startsWith(origin + "/") ? r.continue() : r.abort()));

const out = {};
for (const q of queries) {
  await page.goto(base + "/", { waitUntil: "networkidle" });
  const box = page.getByLabel("Search tenders", { exact: true });
  await box.fill(q);
  await box.press("Enter");
  await page.waitForFunction(() => !/Searching/.test(document.querySelector(".results h2")?.textContent || "Searching"));
  await page.waitForTimeout(400);
  const actions = await page.evaluate(() => [...document.querySelectorAll("button, a")]
    .filter(el => { const r = el.getBoundingClientRect(); return r.width > 0 && r.height > 0; })
    .map(el => (el.getAttribute("aria-label") || el.textContent || "").trim()).filter(Boolean));
  const heading = await page.locator(".results h2").first().textContent();
  const empty = await page.locator(".results .message h3").allTextContents();
  out[q] = { heading: heading.trim(), empty, actions,
             report: actions.filter(a => /report|missing/i.test(a)) };
}
await browser.close();
console.log(JSON.stringify(out));
