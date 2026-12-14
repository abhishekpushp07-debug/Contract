// R29 observation: first view, cards, detail, handoff and recovery on the local archive build. Prints JSON.
const { chromium } = require("playwright");

const base = process.argv[2];
const origin = new URL(base).origin;
const settle = page => page.waitForTimeout(700);

async function context(browser, width, height, failSearch = false) {
  const ctx = await browser.newContext({ viewport: { width, height } });
  const page = await ctx.newPage();
  page.setDefaultTimeout(20000);
  await page.route("**/*", route => {
    const url = route.request().url();
    if (!url.startsWith(origin + "/")) return route.abort();
    if (failSearch && url.startsWith(origin + "/api/v1/tenders?")) return route.abort("failed");
    return route.continue();
  });
  return { ctx, page };
}

const texts = (page, selector) => page.locator(selector).allInnerTexts();
const ids = page => page.locator("[data-tender-id]").evaluateAll(n => n.map(e => e.dataset.tenderId));

(async () => {
  const browser = await chromium.launch();
  const out = {};

  // First view: fresh desktop context, blank URL.
  {
    const { ctx, page } = await context(browser, 1280, 900);
    const first = await page.request.get(base + "/api/v1/tenders");
    const body = await first.json();
    out.api = { mode: body.mode, asOf: body.asOf, total: body.total, keys: Object.keys(body).sort(),
      edition: (await page.request.get(base + "/api/v1/tenders?edition=current")).status(),
      view: (await page.request.get(base + "/api/v1/tenders?view=archive")).status(),
      missing: (await page.request.get(base + "/api/v1/tenders/no-such-tender")).status(),
      missingLot: (await page.request.get(base + "/api/v1/tenders/bsbccl-nit04-2026?lot=99")).status(),
      coverageKeys: Object.keys(await (await page.request.get(base + "/api/v1/coverage")).json()).sort() };
    await page.goto(base + "/", { waitUntil: "networkidle" });
    await settle(page);
    const body_text = await page.locator("body").innerText();
    out.firstView = { url: await page.evaluate(() => location.search), hero: await texts(page, ".hero p"),
      liveMentions: (body_text.match(/[^.\n]*\blive\b[^.\n]*/gi) || []).map(s => s.trim()),
      coverageLinks: await page.locator("a[href*='coverage']").evaluateAll(n => n.map(a => a.getAttribute("href"))),
      archiveChoice: await page.getByRole("button", { name: /archive/i }).count() +
        await page.getByRole("link", { name: /^archive$/i }).count(),
      ids: await ids(page) };
    // Unknown amounts on cards across both pages.
    await page.getByRole("button", { name: /Load more tenders/ }).click();
    await settle(page);
    const cards = await page.locator("[data-tender-id]").evaluateAll(n => n.map(e => ({
      id: e.dataset.tenderId,
      facts: [...e.querySelectorAll(".facts > div")].map(d => [d.querySelector("dt")?.innerText, d.querySelector("dd")?.innerText]),
      reference: e.querySelector(".reference")?.innerText, buyer: e.querySelector(".buyer")?.innerText })));
    out.cards = { count: cards.length, zeroRupee: cards.filter(c => c.facts.some(f => /₹\s*0(?![\d,])/.test(f[1] || ""))).map(c => c.id),
      nlsiu: cards.find(c => c.id === "nlsiu-academic-2025"), iitk: cards.find(c => c.id === "iitk-boundary-38"),
      unknownLabels: [...new Set(cards.flatMap(c => c.facts.filter(f => !/₹/.test(f[1] || "")).map(f => f[0] + ": " + f[1])))] };
    // Page two position: open the last card, go Back, check the card is the one in view.
    const last = page.locator("[data-tender-id]").last();
    const lastId = await last.getAttribute("data-tender-id");
    await last.scrollIntoViewIfNeeded();
    const before = await page.evaluate(() => window.scrollY);
    await last.locator("button.open-card").click();
    await page.locator("dialog[open]").waitFor();
    await settle(page);
    await page.goBack();
    await settle(page);
    const box = await page.locator(`[data-tender-id="${lastId}"]`).boundingBox().catch(() => null);
    out.pageTwoBack = { lastId, scrollBefore: before, scrollAfter: await page.evaluate(() => window.scrollY),
      url: await page.evaluate(() => location.search), cardsAfter: (await ids(page)).length,
      cardInView: !!box && box.y >= 0 && box.y < 900, focused: await page.evaluate(() =>
        document.activeElement?.closest("[data-tender-id]")?.dataset.tenderId || null) };
    await ctx.close();
  }

  // Filters across Back, selected lot, missing notice and handoff links (desktop).
  {
    const { ctx, page } = await context(browser, 1280, 900);
    await page.goto(base + "/?state=Bihar&district=Saharsa&buyer=" +
      encodeURIComponent("Bihar State Building Construction Corporation Ltd."), { waitUntil: "networkidle" });
    await settle(page);
    const listed = await ids(page);
    await page.locator("button.open-card").first().click();
    await page.locator("dialog[open]").waitFor();
    await settle(page);
    const opened = await page.evaluate(() => location.search);
    await page.goBack();
    await settle(page);
    out.back = { listed, opened, url: await page.evaluate(() => location.search),
      state: await page.getByLabel("State or union territory").first().inputValue(),
      district: await page.getByLabel("Worksite district").first().inputValue(),
      department: await page.locator("#buyer-value").innerText(),
      chips: await texts(page, ".chips button") };

    await page.goto(base + "/?tender=bsbccl-nit04-2026&lot=02", { waitUntil: "networkidle" });
    await settle(page);
    const dialog = page.locator("dialog[open]");
    out.lot = { heading: await dialog.locator("h3").first().innerText(),
      pressed: await dialog.locator(".lot-switch [aria-pressed=true], .lot-switch [aria-current]").allInnerTexts(),
      reference: await dialog.locator(".reference").first().innerText(),
      department: await dialog.locator("p.buyer").innerText(),
      dates: await dialog.locator("p.issued, p.submission-start, .deadline dd").allInnerTexts(),
      documents: await dialog.locator("a.document").evaluateAll(n => n.map(a => [a.innerText, a.getAttribute("href")])),
      official: await dialog.getByRole("link", { name: /Official source/ }).getAttribute("href"),
      route: await dialog.locator("a[href*='eproc2']").count() };

    await page.goto(base + "/?tender=no-such-tender", { waitUntil: "load" });
    await page.waitForTimeout(3000);
    const requests = [];
    page.on("request", r => { if (r.url().includes("/api/v1/tenders")) requests.push(new URL(r.url()).pathname); });
    await page.waitForTimeout(2000);
    out.missing = { dialog: (await page.locator("dialog[open]").innerText()).replace(/\s+/g, " ").trim(),
      laterRequests: requests.length,
      url: await page.evaluate(() => location.search), headings: await page.locator("dialog[open] h2").allInnerTexts() };
    await page.goto(base + "/?tender=bsbccl-nit04-2026&lot=99", { waitUntil: "load" });
    await page.waitForTimeout(3000);
    out.missingLot = { text: (await page.locator("dialog[open] [role=alert]").allInnerTexts()).join(" | "),
      url: await page.evaluate(() => location.search) };

    // Department picker with a spelling that matches nothing.
    await page.goto(base + "/", { waitUntil: "networkidle" });
    await settle(page);
    const trigger = page.locator("button.buyer-trigger");
    if (!(await trigger.isVisible())) await page.locator("button.filter-toggle").click();
    await trigger.click();
    await page.getByLabel("Search department names").fill("Zila Parishad Saharsaa");
    await page.waitForTimeout(900);
    const picker = page.locator("dialog[open]");
    out.picker = { text: (await picker.innerText()).replace(/\s+/g, " ").trim(),
      actions: await picker.locator("button, a").evaluateAll(n => n.map(e => e.getAttribute("aria-label") || e.innerText.trim())),
      missingEntry: await picker.getByText(/missing|not listed|suggest|request|add a department/i).count() };
    await ctx.close();
  }

  // Failed search vs valid zero-match search.
  {
    const zero = await context(browser, 1280, 900);
    await zero.page.goto(base + "/?q=zzqxv", { waitUntil: "networkidle" });
    await settle(zero.page);
    const failed = await context(browser, 1280, 900, true);
    await failed.page.goto(base + "/?q=zzqxv", { waitUntil: "networkidle" });
    await failed.page.waitForTimeout(1500);
    const read = async page => ({ count: await page.locator(".toolbar h2").innerText(),
      message: (await page.locator(".results .message").innerText().catch(() => "")).replace(/\s+/g, " ").trim(),
      alert: await page.locator(".results [role=alert]").count(),
      retry: await page.getByRole("button", { name: "Try again" }).count() });
    out.recovery = { zero: await read(zero.page), failed: await read(failed.page) };
    await zero.ctx.close();
    await failed.ctx.close();
  }

  // Narrow phone: 320 px, longest unbroken reference.
  {
    const { ctx, page } = await context(browser, 320, 640);
    await page.goto(base + "/?q=" + encodeURIComponent("F.TTDC/MISC/7(41)/89/P-1/4489"), { waitUntil: "networkidle" });
    await settle(page);
    const list = { ids: await ids(page), scrollWidth: await page.evaluate(() => document.documentElement.scrollWidth) };
    await page.goto(base + "/?tender=ttdc-vehicle-4489&lot=works", { waitUntil: "networkidle" });
    await settle(page);
    const link = page.locator("dialog[open]").getByRole("link", { name: /Official source/ });
    const box = await link.boundingBox();
    out.narrow = { list, detailScrollWidth: await page.evaluate(() => document.documentElement.scrollWidth),
      dialogScrollWidth: await page.locator("dialog[open] .detail-content").evaluate(e => e.scrollWidth - e.clientWidth),
      reference: await page.locator("dialog[open] .reference").first().innerText(),
      official: box && { x: Math.round(box.x), right: Math.round(box.x + box.width), y: Math.round(box.y),
        bottom: Math.round(box.y + box.height) }, visible: await link.isVisible() };
    await ctx.close();
  }

  // Exit walk: three notices from the same edition, phone and desktop, lot scope and official handoff.
  out.exit = {};
  for (const [name, width, height] of [["phone", 320, 640], ["desktop", 1280, 900]]) {
    const { ctx, page } = await context(browser, width, height);
    const rows = {};
    for (const [tender, lot] of [["iitk-boundary-38", "works"], ["bsbccl-nit04-2026", "02"], ["karaikal-roads-26", "26-01"]]) {
      await page.goto(base + "/?tender=" + tender + "&lot=" + encodeURIComponent(lot), { waitUntil: "networkidle" });
      await settle(page);
      const dialog = page.locator("dialog[open]");
      const official = dialog.getByRole("link", { name: /Official source/ });
      const box = await official.boundingBox();
      rows[tender] = { url: await page.evaluate(() => location.search),
        lotLine: (await dialog.locator(".lot-line").first().innerText()).trim(),
        pressed: await dialog.locator(".lot-switch [aria-pressed=true]").allInnerTexts(),
        reference: await dialog.locator(".reference").first().innerText(),
        documents: await dialog.locator("a.document").evaluateAll(n => n.map(a => a.getAttribute("href"))),
        official: await official.getAttribute("href"),
        officialInView: !!box && box.x >= 0 && box.x + box.width <= width,
        scrollWidth: await page.evaluate(() => document.documentElement.scrollWidth),
        asOf: (await page.request.get(base + "/api/v1/tenders?ids=" + tender).then(r => r.json())).asOf };
    }
    out.exit[name] = rows;
    await ctx.close();
  }

  await browser.close();
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
