// R30 observation of the local archive build: relevance via the API, design, timing and slow responses. Prints JSON.
const { chromium } = require("playwright");
const http = require("http");

const base = process.argv[2];
const sections = (process.argv[3] || "api,design,timing,slow").split(",");
const origin = new URL(base).origin;
const settle = page => page.waitForTimeout(600);
const LONG = "Meghalaya Public Works Department, Roads, Central Road Branch";
const PROFILE_3G = { offline: false, latency: 150, downloadThroughput: 1600 * 1000 / 8, uploadThroughput: 750 * 1000 / 8 };

async function context(browser, options = {}, intercept = true) {
  const ctx = await browser.newContext({ viewport: { width: 1280, height: 900 }, ...options });
  const page = await ctx.newPage();
  page.setDefaultTimeout(40000);
  // Interception disables the HTTP cache, so timing contexts skip it (the build makes no outside requests).
  if (intercept) await page.route("**/*", route => route.request().url().startsWith(origin + "/") ? route.continue() : route.abort());
  return { ctx, page };
}
const json = async (page, path) => (await page.request.get(base + path)).json();

// In-page timer: marks the input event that sets the query and the first usable card for it (one clock).
const TIMER = () => {
  window.__r30 = { marks: {} };
  document.addEventListener("input", e => {
    const t = e.target;
    if (!(t instanceof HTMLInputElement) || t.name !== "q" || !window.__r30.want) return;
    if (t.value !== window.__r30.want.q) return;
    const marks = window.__r30.marks = { submit: performance.now() };
    const tick = () => {
      const heading = document.querySelector(".toolbar h2")?.textContent || "";
      if (heading.startsWith("Searching")) marks.indicator ??= performance.now();
      const cards = document.querySelector(".cards");
      const card = cards?.querySelector(`[data-tender-id="${window.__r30.want.id}"] button.open-card`);
      const hydrated = card && Object.keys(card).some(k => k.startsWith("__reactProps"));
      if (marks.indicator !== undefined && cards && cards.getAttribute("aria-busy") === "false" && hydrated &&
          /^\d+ tenders?$/.test(heading)) {
        marks.card = performance.now();
        const api = performance.getEntriesByType("resource").filter(r => r.name.includes("/api/v1/tenders?") &&
          new URL(r.name).searchParams.get("q") === window.__r30.want.q).pop();
        if (api) marks.api = { requestStart: api.requestStart, responseStart: api.responseStart, responseEnd: api.responseEnd,
          transfer: api.transferSize };
        return;
      }
      requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  }, true);
};

async function timedSearch(page, q, id) {
  await page.evaluate(([q, id]) => { window.__r30.want = { q, id }; window.__r30.marks = {}; }, [q, id]);
  await page.getByLabel("Search tenders").fill(q);
  await page.waitForFunction(() => window.__r30.marks.card !== undefined, null, { timeout: 40000 });
  return page.evaluate(() => window.__r30.marks);
}

async function navToCard(page, url, id) {
  const start = Date.now();
  await page.goto(url, { waitUntil: "commit" });
  await page.waitForFunction(id => {
    const b = document.querySelector(`.cards[aria-busy=false] [data-tender-id="${id}"] button.open-card`);
    return b && Object.keys(b).some(k => k.startsWith("__reactProps"));
  }, id, { timeout: 40000, polling: "raf" });
  const nav = await page.evaluate(() => {
    const n = performance.getEntriesByType("navigation")[0];
    return { readyAt: performance.now(), responseEnd: n.responseEnd,
      resources: performance.getEntriesByType("resource").length,
      cached: performance.getEntriesByType("resource").filter(r => r.transferSize === 0 && r.decodedBodySize > 0).length,
      bytes: performance.getEntriesByType("resource").reduce((s, r) => s + r.transferSize, 0) + n.transferSize };
  });
  return { ...nav, wallMs: Date.now() - start };
}

function box(e) { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height].map(v => Math.round(v * 10) / 10); }

(async () => {
  const browser = await chromium.launch();
  const out = {};

  if (sections.includes("api")) {
    const { ctx, page } = await context(browser);
    const ids = async q => (await json(page, "/api/v1/tenders?" + q)).items.map(t => [t.id, t.buyer, t.matchedLotId]);
    out.api = {};
    for (const q of ["BSBCCL", "IITK", "NLSIU", "4489", "52433", "5098", "NIT-04/2026-27", "38", "IIT Kanpur", "सहरसा"])
      out.api[q] = await ids("q=" + encodeURIComponent(q));
    out.api.districts = {
      darbhanga: await ids("state=Bihar&district=Darbhanga"), saharsa: await ids("state=Bihar&district=Saharsa"),
      darbhangaHouse: await ids("q=" + encodeURIComponent("Darbhanga House")),
      delhiDistricts: (await json(page, "/api/v1/tenders?state=Delhi")).districts || null };
    // Card and API deadline for lot 02 against the archived corrigendum (stand-in for the official clause).
    const lot = await json(page, "/api/v1/tenders/bsbccl-nit04-2026?lot=02");
    const lotRow = (lot.lots || lot.tender?.lots || []).find(l => l.id === "02") || lot.lot || null;
    await page.goto(base + "/?state=Bihar&district=Saharsa", { waitUntil: "networkidle" });
    await settle(page);
    const card = page.locator('[data-tender-id="bsbccl-nit04-2026"]');
    out.api.deadline = { api: lotRow && lotRow.deadline, apiKeys: Object.keys(lot).sort(),
      card: (await card.locator(".deadline dd").first().innerText()).replace(/\s+/g, " ").trim(),
      matched: (await json(page, "/api/v1/tenders?state=Bihar&district=Saharsa")).items[0].matchedLotId };
    await ctx.close();
  }

  if (sections.includes("design")) {
    out.contrast = {};
    for (const width of [320, 1280]) {
      const { ctx, page } = await context(browser, { viewport: { width, height: 900 } });
      await page.goto(base + "/", { waitUntil: "networkidle" });
      await settle(page);
      if (width < 880) { await page.locator("button.filter-toggle").click(); await settle(page); }
      out.contrast[width] = await page.locator(".primary:visible, .filter-toggle:visible").evaluateAll(nodes => nodes.map(e => {
        const s = getComputedStyle(e), r = e.getBoundingClientRect();
        const range = document.createRange();
        range.selectNodeContents(e);
        const rects = [...range.getClientRects()].filter(t => t.width > 1);
        const walker = document.createTreeWalker(e, NodeFilter.SHOW_TEXT), boxes = [];
        for (let n = walker.nextNode(); n; n = walker.nextNode()) {
          if (!n.textContent.trim() || n.parentElement.closest(".count")) continue;
          const g = document.createRange(); g.selectNodeContents(n); boxes.push(g.getBoundingClientRect());
        }
        const tr = boxes.length ? { x: Math.min(...boxes.map(b => b.x)), y: Math.min(...boxes.map(b => b.y)),
          width: Math.max(...boxes.map(b => b.right)) - Math.min(...boxes.map(b => b.x)),
          height: Math.max(...boxes.map(b => b.bottom)) - Math.min(...boxes.map(b => b.y)) } : null;
        return { id: (e.innerText || e.getAttribute("aria-label") || "").trim().replace(/\s+/g, " ").slice(0, 30),
          color: s.color, backgroundImage: s.backgroundImage.slice(0, 200), fontPx: parseFloat(s.fontSize), weight: Number(s.fontWeight),
          element: [Math.round(r.width * 10) / 10, Math.round(r.height * 10) / 10],
          textBox: tr && [tr.x - r.x, tr.y - r.y, tr.width, tr.height].map(v => Math.round(v * 10) / 10), parts: rects.length };
      }));
      await ctx.close();
    }

    out.layout = {};
    for (const width of [320, 390]) {
      out.layout[width] = {};
      for (const [variant, query] of [["default", ""], ["long", "?buyer=" + encodeURIComponent(LONG)]]) {
        const { ctx, page } = await context(browser, { viewport: { width, height: 1400 } });
        await page.goto(base + "/" + query, { waitUntil: "networkidle" });
        await settle(page);
        await page.locator("button.filter-toggle").click();
        await settle(page);
        const controls = await page.evaluate(() => {
          const pick = [["more-filters", "button.advanced-button"], ["scope-all", ".scope label:nth-of-type(1)"],
            ["scope-national", ".scope label:nth-of-type(2)"], ["state", "select[aria-label='State or union territory']"],
            ["district", "select[aria-label='Worksite district']"], ["category", "select[aria-label='Category']"],
            ["department", "button.buyer-trigger"], ["amended", "label.amended"], ["show-results", "#filter-form button.primary:not(.advanced-button)"]];
          return pick.map(([id, sel]) => {
            const e = document.querySelector(sel);
            if (!e) return { id, missing: true };
            const r = e.getBoundingClientRect();
            const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
            return { id, box: [r.x, r.y, r.width, r.height].map(v => Math.round(v * 10) / 10),
              covered: !(hit && (e === hit || e.contains(hit) || hit.contains(e) || hit.closest("label") === e.closest("label"))),
              disabled: !!e.disabled, scrollOver: e.scrollWidth - e.clientWidth };
          });
        });
        const opened = {};
        for (const [id, sel] of [["department", "button.buyer-trigger"], ["more-filters", "button.advanced-button"]]) {
          await page.locator(sel).click();
          const dialog = page.locator("dialog[open]");
          await dialog.waitFor();
          await settle(page);
          const dbox = await dialog.evaluate(e => { const r = e.getBoundingClientRect(); return [r.x, r.y, r.width, r.height]; });
          const inner = await dialog.locator("button:visible, input:visible, select:visible").evaluateAll(n => n.map(e => {
            const r = e.getBoundingClientRect();
            const hit = document.elementFromPoint(r.x + r.width / 2, r.y + r.height / 2);
            const cx = r.x + r.width / 2, cy = r.y + r.height / 2;
            let shown = r.height > 0 && cy > 0 && cy < innerHeight;
            for (let a = e.parentElement; a && shown; a = a.parentElement) {
              const o = getComputedStyle(a).overflowY;
              if (o === "auto" || o === "scroll" || o === "hidden") { const q = a.getBoundingClientRect(); shown = cy > q.top && cy < q.bottom; }
            }
            return { covered: shown && !(hit && (e === hit || e.contains(hit))), beyond: r.x + r.width > innerWidth + 0.5 };
          }));
          opened[id] = { open: true, box: dbox.map(v => Math.round(v)), coveredInside: inner.filter(i => i.covered).length,
            beyondRight: inner.filter(i => i.beyond).length };
          await page.keyboard.press("Escape");
          await settle(page);
        }
        for (const id of ["state", "district", "category"]) {
          const sel = page.locator(`select[aria-label='${{ state: "State or union territory", district: "Worksite district", category: "Category" }[id]}']`);
          await sel.focus();
          opened[id] = { open: await sel.evaluate(e => document.activeElement === e && !e.disabled), options: await sel.locator("option").count() };
        }
        const trigger = await page.locator("button.buyer-trigger").evaluate(e => {
          const span = e.querySelector("#buyer-value"), s = getComputedStyle(span);
          return { label: span.textContent, title: e.title, describedBy: document.getElementById(e.getAttribute("aria-describedby"))?.textContent,
            height: Math.round(e.getBoundingClientRect().height), whiteSpace: getComputedStyle(e).whiteSpace, textOverflow: s.textOverflow,
            truncated: span.scrollWidth > span.clientWidth };
        });
        out.layout[width][variant] = { controls, opened, trigger,
          pageOverflow: await page.evaluate(() => document.documentElement.scrollWidth - innerWidth) };
        await ctx.close();
      }
    }

    // Keyboard and selected-tab cues inside More filters, with reduced motion.
    {
      const { ctx, page } = await context(browser, { reducedMotion: "reduce" });
      await page.goto(base + "/", { waitUntil: "networkidle" });
      await settle(page);
      await page.locator("button.advanced-button").click();
      await page.locator("dialog[open] [role=tablist]").waitFor();
      await settle(page);
      const state = () => page.evaluate(() => {
        const a = document.activeElement, s = getComputedStyle(a);
        return { focused: a.id || a.tagName, role: a.getAttribute("role") || a.tagName.toLowerCase(),
          name: (a.getAttribute("aria-label") || a.innerText || "").trim(),
          focus_ring_px: s.outlineStyle === "none" ? 0 : parseFloat(s.outlineWidth),
          selected: [...document.querySelectorAll("[role=tab][aria-selected=true]")].map(t => t.id) };
      });
      const steps = [];
      for (let i = 0; i < 20; i++) {
        await page.keyboard.press("Tab");
        const s = await state();
        steps.push({ key: "Tab", ...s });
        if (s.role === "tab") break;
      }
      await page.keyboard.press("ArrowRight");
      steps.push({ key: "ArrowRight", ...(await state()) });
      await page.keyboard.press("Enter");
      steps.push({ key: "Enter", ...(await state()) });
      const aria = await page.locator("dialog[open] [role=tablist]").ariaSnapshot();
      const cues = await page.evaluate(() => {
        const list = document.querySelector("dialog[open] [role=tablist]");
        const lens = getComputedStyle(list, "::before");
        const m = new DOMMatrixReadOnly(lens.transform === "none" ? undefined : lens.transform);
        const lr = list.getBoundingClientRect();
        const lensBox = { x: lr.x + parseFloat(lens.left) + m.m41, w: parseFloat(lens.width) };
        const read = t => { const s = getComputedStyle(t), r = t.getBoundingClientRect();
          const centre = r.x + r.width / 2;
          return { id: t.id, font_weight: Number(s.fontWeight), outline_px: s.outlineStyle === "none" ? 0 : parseFloat(s.outlineWidth),
            underline: s.textDecorationLine.includes("underline"), color: s.color,
            indicator_under: centre > lensBox.x && centre < lensBox.x + lensBox.w,
            indicator_animating: list.getAnimations({ subtree: true }).some(a => a.playState === "running"),
            aria_selected: t.getAttribute("aria-selected") === "true" }; };
        const tabs = [...list.querySelectorAll("[role=tab]")];
        return { selected: read(tabs.find(t => t.getAttribute("aria-selected") === "true")),
          other: read(tabs.find(t => t.getAttribute("aria-selected") !== "true")), lensTransform: lens.transform,
          lensTransition: lens.transitionDuration, lensAnimation: lens.animationName };
      });
      out.tabs = { steps, aria, cues };
      // Without colour: forced colours mode.
      await page.emulateMedia({ forcedColors: "active", reducedMotion: "reduce" });
      await settle(page);
      out.tabs.forced = await page.evaluate(() => {
        const t = document.querySelector("dialog[open] [role=tab][aria-selected=true]"), o = document.querySelector("dialog[open] [role=tab][aria-selected=false]");
        const v = e => { const s = getComputedStyle(e); return { outline: s.outlineStyle + " " + s.outlineWidth, weight: s.fontWeight }; };
        return { selected: v(t), other: v(o) };
      });
      await ctx.close();
    }

    // Reduced motion with 200 % zoom (640 x 450 CSS px at scale 2) and a root font-size doubling probe.
    {
      const { ctx, page } = await context(browser, { reducedMotion: "reduce", viewport: { width: 640, height: 450 }, deviceScaleFactor: 2 });
      await page.goto(base + "/", { waitUntil: "networkidle" });
      await settle(page);
      const running = () => page.evaluate(() => document.getAnimations().filter(a => a.playState === "running").map(a => {
        const props = [...new Set((a.effect?.getKeyframes() || []).flatMap(k => Object.keys(k)).filter(k => !["offset", "easing", "composite", "computedOffset"].includes(k)))];
        return { name: a.animationName || a.transitionProperty, target: (a.effect?.target?.className || a.effect?.target?.tagName) + (a.effect?.pseudoElement || ""),
          props, moves: props.some(k => /transform|translate|scale|rotate|^left$|^top$/.test(k)), ms: a.effect?.getTiming().duration };
      }));
      const clipped = () => page.evaluate(() => [...document.querySelectorAll("button, a, select, label, h1, h2, h3, .reference, .buyer, dd, dt")]
        .filter(e => e.offsetParent && getComputedStyle(e).visibility !== "hidden")
        .filter(e => { const s = getComputedStyle(e); return (s.overflowX !== "visible" || s.textOverflow === "ellipsis") && e.scrollWidth > e.clientWidth + 1; })
        .map(e => (e.className || e.tagName) + ":" + (e.innerText || "").trim().slice(0, 30)));
      const anim = { initial: await running() };
      await page.locator("button.filter-toggle").click(); anim.filters = await running();
      await page.locator("button.advanced-button").click(); await page.locator("dialog[open]").waitFor();
      anim.dialog = await running();
      await page.locator("dialog[open] [role=tab]").nth(1).click(); anim.tab = await running();
      const dialogClipped = await clipped();
      await page.keyboard.press("Escape"); await settle(page);
      await page.getByRole("button", { name: /Load more tenders/ }).click(); anim.loadMore = await running();
      await settle(page);
      const pageClipped = await clipped();
      const rem = await page.evaluate(() => {
        const nodes = [...document.querySelectorAll("h1, h2, h3, p, button, a, label, dd, dt, select")].filter(e => e.offsetParent);
        const before = nodes.map(e => parseFloat(getComputedStyle(e).fontSize));
        document.documentElement.style.fontSize = "200%";
        const after = nodes.map(e => parseFloat(getComputedStyle(e).fontSize));
        document.documentElement.style.fontSize = "";
        return { elements: nodes.length, scaled: after.filter((v, i) => v >= before[i] * 1.9).length };
      });
      out.motion = { running: anim, dialogClipped, pageClipped,
        overflow: await page.evaluate(() => document.documentElement.scrollWidth - innerWidth), rootFontDoubling: rem };
      await ctx.close();
    }

    // Narrow card fields at 320 px with a Hindi title, a grouped rupee value and an unbroken reference.
    {
      const { ctx, page } = await context(browser, { viewport: { width: 320, height: 700 } });
      await page.goto(base + "/?q=museum", { waitUntil: "networkidle" });
      await settle(page);
      const fields = { title: "बाबा कारू खिरहर संग्रहालय भवन का निर्माण कार्य, सहरसा", reference: "BSBCCL/NIT-04/2026-27/WORK-02/SAHARSA/MUSEUM/R3",
        estimate: "₹13,61,62,606" };
      const measure = () => page.evaluate(() => {
        const card = document.querySelector('[data-tender-id="bsbccl-nit04-2026"]');
        const get = { title: card.querySelector("button.open-card span"), reference: card.querySelector(".reference"),
          estimate: [...card.querySelectorAll(".facts > div")].find(d => /Estimate/i.test(d.querySelector("dt")?.innerText || ""))?.querySelector("dd") };
        return Object.fromEntries(Object.entries(get).map(([k, e]) => [k, e && { visible: e.innerText, scroll_width: e.scrollWidth, client_width: e.clientWidth,
          scroll_height: e.scrollHeight, client_height: e.clientHeight, clamp: getComputedStyle(e).webkitLineClamp }]));
      });
      const original = await measure();
      await page.evaluate(f => {
        const card = document.querySelector('[data-tender-id="bsbccl-nit04-2026"]');
        card.querySelector("button.open-card span").textContent = f.title;
        card.querySelector(".reference").textContent = f.reference;
        const dd = [...card.querySelectorAll(".facts > div")].find(d => /Estimate/i.test(d.querySelector("dt")?.innerText || ""))?.querySelector("dd");
        if (dd) dd.textContent = f.estimate;
      }, fields);
      await page.evaluate(() => document.fonts.ready);
      await settle(page);
      const combined = await measure();
      const overflow = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      // A longer Hindi title of the kind issuers print (synthetic wording) against the card's line clamp.
      const longTitle = "बाबा कारू खिरहर संग्रहालय भवन का निर्माण कार्य, सहरसा जिला, बिहार राज्य भवन निर्माण निगम लिमिटेड द्वारा आमंत्रित निविदा";
      await page.evaluate(t => { document.querySelector('[data-tender-id="bsbccl-nit04-2026"] button.open-card span').textContent = t; }, longTitle);
      await settle(page);
      const longMeasure = await measure();
      const label = await page.locator('[data-tender-id="bsbccl-nit04-2026"] button.open-card').getAttribute("aria-label");
      out.wrap = { source: fields, original, combined, overflow, longTitle, long: longMeasure.title, openCardLabel: label,
        fonts: await page.evaluate(() => [...document.fonts].filter(f => f.status === "loaded").map(f => f.family + " " + f.unicodeRange.slice(0, 24))) };
      await ctx.close();
    }
  }

  if (sections.includes("timing")) {
    // Cold (fresh context) and warm (same context, caches intact) navigation to the first usable card.
    out.nav = { cold: [], warm: [] };
    for (let i = 0; i < 3; i++) {
      const { ctx, page } = await context(browser, {}, false);
      out.nav.cold.push(await navToCard(page, base + "/?q=museum", "bsbccl-nit04-2026"));
      out.nav.warm.push(await navToCard(page, base + "/?q=museum", "bsbccl-nit04-2026"));
      await ctx.close();
    }
    // Submit-to-card on one clock, then with a fixed 300 ms delay after the last response byte.
    const searchRuns = async (delay, n) => {
      const { ctx, page } = await context(browser, {}, false);
      await page.addInitScript(TIMER);
      if (delay) await page.addInitScript(ms => {
        const json = Response.prototype.json;
        Response.prototype.json = async function () { const body = await json.call(this); await new Promise(r => setTimeout(r, ms)); return body; };
      }, delay);
      await page.goto(base + "/", { waitUntil: "networkidle" });
      await settle(page);
      const rows = [];
      for (let i = 0; i < n; i++) {
        const q = i % 2 ? "Saharsa museum" : "museum";
        rows.push(await timedSearch(page, q, "bsbccl-nit04-2026"));
        await page.getByLabel("Clear search").click();
        await settle(page);
      }
      await ctx.close();
      return rows;
    };
    out.search = { plain: await searchRuns(0, 4), delayed: await searchRuns(300, 2) };
    // Fixed 3G profile, warm asset cache: ten submit-to-action trials.
    {
      const { ctx, page } = await context(browser, {}, false);
      await page.addInitScript(TIMER);
      await page.goto(base + "/", { waitUntil: "networkidle" });
      const cdp = await ctx.newCDPSession(page);
      await cdp.send("Network.enable");
      await cdp.send("Network.emulateNetworkConditions", PROFILE_3G);
      const trials = [];
      for (let i = 0; i < 10; i++) {
        const q = ["museum", "Saharsa museum"][i % 2];
        trials.push(await timedSearch(page, q, "bsbccl-nit04-2026"));
        await page.getByLabel("Clear search").click();
        await page.waitForFunction(() => /^\d+ tenders?$/.test(document.querySelector(".toolbar h2")?.textContent || ""), null, { timeout: 40000 });
        await settle(page);
      }
      out.threeG = { profile: { latency_ms: 150, down_kbps: 1600, up_kbps: 750 }, cache: "warm-assets", trials };
      await ctx.close();
    }
    // Transfer log, declared versus transferred fonts and script coverage on a Hindi-heavy results page.
    {
      const { ctx, page } = await context(browser, { viewport: { width: 390, height: 844 } }, false);
      const sizes = {}, urls = {};
      const cdp = await ctx.newCDPSession(page);
      await cdp.send("Network.enable");
      cdp.on("Network.responseReceived", e => { urls[e.requestId] = [e.response.url, e.type]; });
      cdp.on("Network.loadingFinished", e => { if (urls[e.requestId]) sizes[urls[e.requestId][0]] = [urls[e.requestId][1], e.encodedDataLength]; });
      await page.coverage.startJSCoverage();
      await page.goto(base + "/?q=" + encodeURIComponent("सहरसा"), { waitUntil: "networkidle" });
      await page.evaluate(() => {
        for (const s of document.querySelectorAll("[data-tender-id] button.open-card span")) s.textContent = "बाबा कारू खिरहर संग्रहालय भवन, सहरसा";
      });
      await page.evaluate(() => document.fonts.ready);
      await page.waitForTimeout(1200);
      const cov = await page.coverage.stopJSCoverage();
      const text = await page.evaluate(() => document.body.innerText);
      const faces = await page.evaluate(() => [...document.fonts].map(f => ({ family: f.family, range: f.unicodeRange, status: f.status })));
      const scripts = cov.filter(c => c.url.startsWith(origin + "/_next/")).map(c => {
        // V8 block coverage: inner ranges override outer ones; count bytes whose innermost range ran.
        const len = c.source ? c.source.length : 0, ran = new Uint8Array(len);
        const ranges = c.functions.flatMap(f => f.ranges).sort((a, b) => a.startOffset - b.startOffset || b.endOffset - a.endOffset);
        for (const r of ranges) ran.fill(r.count > 0 ? 1 : 0, r.startOffset, Math.min(r.endOffset, len));
        return { url: c.url.replace(origin, ""), bytes: len, used: ran.reduce((a, b) => a + b, 0) };
      });
      const devanagari = [...new Set(text)].filter(c => c >= "\u0900" && c <= "\u097f");
      const glyphs = await page.evaluate(chars => chars.map(c => document.fonts.check("16px 'Noto Sans Devanagari Variable'", c)), devanagari);
      await ctx.close();
      const fontsLoaded = Object.entries(sizes).filter(([, [t]]) => t === "Font").map(([u, [, b]]) => ({ url: u.replace(origin, ""), bytes: b }));
      out.assets = { total: Object.values(sizes).reduce((t, [, b]) => t + b, 0), fontsLoaded,
        facesDeclared: faces.length, facesLoaded: faces.filter(f => f.status === "loaded").map(f => f.family + " " + f.range.slice(0, 20)),
        scripts, scriptBytes: scripts.reduce((t, x) => t + x.bytes, 0), scriptUsed: scripts.reduce((t, x) => t + x.used, 0),
        devanagariChars: devanagari.length, devanagariReady: glyphs.every(Boolean) };
    }
  }

  if (sections.includes("slow")) {
    // A local stub streams the real API answer in timed chunks; "pause" stops after the first chunk.
    let mode = "stream";
    const stub = http.createServer(async (req, res) => {
      const real = await fetch(base + req.url).then(r => r.text());
      res.writeHead(200, { "content-type": "application/json" });
      const parts = 5, size = Math.ceil(real.length / parts);
      for (let i = 0; i < parts; i++) {
        res.write(real.slice(i * size, (i + 1) * size));
        if (mode === "pause" && i === 0) return; // never ends: the page must time out
        await new Promise(r => setTimeout(r, 400));
      }
      res.end();
    });
    await new Promise(r => stub.listen(0, "127.0.0.1", r));
    const stubBase = "http://127.0.0.1:" + stub.address().port;
    const { ctx, page } = await context(browser);
    await page.route(u => u.href.startsWith(origin + "/api/v1/tenders?") && u.searchParams.get("q") === "museum",
      route => route.continue({ url: stubBase + new URL(route.request().url()).pathname + new URL(route.request().url()).search }));
    await page.goto(base + "/", { waitUntil: "networkidle" });
    await settle(page);
    const watch = () => page.evaluate(() => new Promise(resolve => {
      const t0 = performance.now(), ev = [];
      const seen = new Set();
      const tick = () => {
        const t = Math.round(performance.now() - t0);
        const h = document.querySelector(".toolbar h2")?.textContent || "";
        const add = k => { if (!seen.has(k)) { seen.add(k); ev.push({ t, kind: k, heading: h }); } };
        if (h.startsWith("Searching")) add("indicator_on");
        if (seen.has("indicator_on")) {
          if (!h.startsWith("Searching")) add("indicator_off");
          if (h === "Search paused") add("timeout");
          if ([...document.querySelectorAll(".results button")].some(b => b.innerText.trim() === "Try again")) add("recovery");
          if (document.querySelector('.cards[aria-busy=false] [data-tender-id="bsbccl-nit04-2026"]') && /^\d+ tenders?$/.test(h)) add("card");
        }
        if (seen.has("card") || seen.has("recovery") || t > 45000) return resolve(ev);
        requestAnimationFrame(tick);
      };
      requestAnimationFrame(tick);
    }));
    const streamed = watch();
    await page.getByLabel("Search tenders").fill("museum");
    const stream = await streamed;
    await page.getByLabel("Clear search").click();
    await settle(page);
    mode = "pause";
    const paused = watch();
    await page.getByLabel("Search tenders").fill("museum");
    const pause = await paused;
    const panel = (await page.locator(".results .message").innerText().catch(() => "")).replace(/\s+/g, " ").trim();
    mode = "stream";
    const retried = watch();
    await page.getByRole("button", { name: "Try again" }).click();
    const retry = await retried;
    out.slow = { stream, pause, panel, retry };
    await ctx.close();
    stub.close();
  }

  await browser.close();
  console.log(JSON.stringify(out));
})().catch(e => { console.error(e); process.exit(1); });
