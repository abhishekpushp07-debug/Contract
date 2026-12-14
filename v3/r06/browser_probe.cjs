// R06 group 2: drive the local production build and print JSON observations for v3/r06/website.py.
// Usage: node v3/r06/browser_probe.cjs <base-url> <scenario>
// Scenarios: layout-desktop, layout-phone, layout-phone-hindi, keyboard-first, keyboard-third, timing,
//            timing-delayed, timeout-en, timeout-hi. Read-only: no app files are touched and no data is written.
'use strict';
const { chromium } = require('playwright');

const BASE = process.argv[2] || 'http://127.0.0.1:3106';
const SCENARIO = process.argv[3] || 'layout-desktop';
// Synthetic Hindi words used to grow one card title until it wraps to exactly three lines.
const HINDI_WORDS = ('भवन निर्माण कार्य हेतु निविदा सूचना जिला मुख्यालय परिसर में नया प्रशासनिक भवन ' +
  'सड़क नाली और चारदीवारी का निर्माण एवं मरम्मत कार्य वर्ष दो हज़ार छब्बीस').split(' ');

async function measureActions(page, cards) {
  return page.evaluate(({ cards }) => {
    const out = [];
    const vw = document.documentElement.clientWidth;
    const results = [...document.querySelectorAll('article.result')].slice(0, cards);
    for (const card of results) {
      const id = card.getAttribute('data-tender-id');
      const targets = {
        open: card.querySelector('button.open-card'),
        save: card.querySelector('button.save'),
        source: card.querySelector('.card-links a'),
      };
      for (const [action, el] of Object.entries(targets)) {
        if (!el) { out.push({ tender: id, action, present: false }); continue; }
        el.scrollIntoView({ block: 'center', inline: 'nearest' });
        const r = el.getBoundingClientRect();
        const hitEl = document.elementFromPoint(r.left + r.width / 2, r.top + r.height / 2);
        const name = (el.getAttribute('aria-label') || el.textContent || '').trim();
        out.push({ tender: id, action, present: true, x: Math.round(r.left * 10) / 10, y: Math.round(r.top * 10) / 10,
          w: Math.round(r.width * 10) / 10, h: Math.round(r.height * 10) / 10,
          hit: !!hitEl && (hitEl === el || el.contains(hitEl)), name: name.slice(0, 120), vw });
      }
    }
    return out;
  }, { cards });
}

async function growHindiTitle(page) {
  return page.evaluate((words) => {
    const span = document.querySelector('article.result button.open-card span');
    const lineHeight = parseFloat(getComputedStyle(span).lineHeight);
    const lines = () => Math.round(span.scrollHeight / lineHeight);
    let text = '';
    for (const word of words.concat(words)) {
      const next = text ? text + ' ' + word : word;
      span.textContent = next;
      if (lines() > 3) { span.textContent = text; break; }
      text = next;
    }
    return { title: span.textContent, lines: lines(), lineHeight };
  }, HINDI_WORDS);
}

async function layout(browser, width, height, hindi) {
  const page = await browser.newPage({ viewport: { width, height } });
  await page.goto(BASE + '/', { waitUntil: 'networkidle' });
  let title = null;
  if (hindi) title = await growHindiTitle(page);
  const actions = await measureActions(page, 3);
  await page.close();
  return { scenario: 'layout', viewport: { w: width, h: height }, hindi_title: title, actions };
}

async function keyboard(browser, index) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 900 } });
  await page.goto(BASE + '/', { waitUntil: 'networkidle' });
  await page.evaluate(() => { document.activeElement && document.activeElement.blur(); });
  const third = await page.evaluate(i => document.querySelectorAll('button.open-card')[i - 1]
    .closest('article').getAttribute('data-tender-id'), index);
  let presses = 0;
  let focused = null;
  while (presses < 120) {
    await page.keyboard.press('Tab');
    presses += 1;
    focused = await page.evaluate(() => {
      const el = document.activeElement;
      return { cls: el.className || '', tender: el.closest('article') ? el.closest('article').getAttribute('data-tender-id') : null };
    });
    if (focused.cls.includes('open-card') && focused.tender === third) break;
  }
  await page.keyboard.press('Enter');
  await page.waitForSelector('dialog[open]', { timeout: 5000 });
  const opened = await page.evaluate(() => ({ url: location.search, dialog: document.querySelector('dialog[open]').getAttribute('aria-label') }));
  await page.waitForTimeout(300);
  await page.keyboard.press('Escape');
  await page.waitForFunction(() => !document.querySelector('dialog[open]'), null, { timeout: 5000 });
  await page.waitForTimeout(300);
  const after = await page.evaluate(() => {
    const el = document.activeElement;
    return { tag: el.tagName, cls: el.className || '', url: location.search,
      tender: el.closest('article') ? el.closest('article').getAttribute('data-tender-id') : null };
  });
  await page.close();
  const tender = new URLSearchParams(opened.url).get('tender');
  return { scenario: 'keyboard', start_index: index, start_tender: third, tab_presses: presses, mouse_used: false,
    opened_tender: tender, dialog: opened.dialog, focus_after: after };
}

async function timing(browser, delayMs) {
  const context = await browser.newContext({ viewport: { width: 412, height: 860 } });
  const page = await context.newPage();
  const cdp = await context.newCDPSession(page);
  // DevTools "3G" preset: 562.5 ms latency, about 1.44 Mbit/s down, 675 kbit/s up.
  await cdp.send('Network.enable');
  await cdp.send('Network.emulateNetworkConditions', { offline: false, latency: 562.5,
    downloadThroughput: 1.6 * 1000 * 1000 / 8 * 0.9, uploadThroughput: 750 * 1000 / 8 * 0.9 });
  await cdp.send('Emulation.setCPUThrottlingRate', { rate: 4 });
  if (delayMs) {
    await page.route('**/_next/static/chunks/**', async route => {
      await new Promise(resolve => setTimeout(resolve, delayMs));
      await route.continue();
    });
  }
  await page.addInitScript(() => {
    const seen = { card: false, dialog: false };
    const observer = new MutationObserver(() => {
      if (!seen.card && document.querySelector('article.result h3')) {
        seen.card = true; performance.mark('first-card');
        window.__blank = !document.querySelector('article.result h3').textContent.trim();
      }
      if (!seen.dialog && document.querySelector('dialog[open]')) {
        seen.dialog = true; performance.mark('first-card-response');
      }
    });
    observer.observe(document, { childList: true, subtree: true, attributes: true, attributeFilter: ['open'] });
  });
  await page.goto(BASE + '/', { waitUntil: 'commit' });
  await page.waitForSelector('article.result button.open-card', { timeout: 60000 });
  let clicks = 0;
  for (; clicks < 200; clicks++) {
    if (await page.$('dialog[open]')) break;
    await page.click('article.result button.open-card', { timeout: 5000, noWaitAfter: true }).catch(() => {});
    await page.waitForTimeout(100);
  }
  const marks = await page.evaluate(() => Object.fromEntries(performance.getEntriesByType('mark')
    .filter(m => m.name.startsWith('first-')).map(m => [m.name, Math.round(m.startTime)])));
  const blank = await page.evaluate(() => window.__blank === true);
  await context.close();
  return { scenario: 'timing', network: '3G', cpu_slowdown: 4, hydration_delay_ms: delayMs, clicks, marks,
    first_card_blank: blank };
}

async function timeout(browser, query) {
  const context = await browser.newContext({ viewport: { width: 1280, height: 900 } });
  const page = await context.newPage();
  await page.clock.install();
  const requests = [];
  let hold = true;
  await page.route('**/api/v1/tenders?*', async route => {
    requests.push(route.request().url());
    if (hold) return; // never answer the first search: the client timeout must fire
    await route.continue();
  });
  await page.goto(BASE + '/?' + query, { waitUntil: 'load' });
  await page.clock.runFor(500);
  await page.waitForFunction(n => n.length > 0, requests, { timeout: 5000 }).catch(() => {});
  await page.waitForFunction(() => document.querySelector('h2[aria-live]').textContent.includes('Searching'), null, { timeout: 5000 });
  await page.clock.fastForward(31000);
  await page.waitForFunction(() => document.body.textContent.includes('Search is unavailable'), null, { timeout: 5000 });
  const shown = await page.evaluate(() => ({
    heading: document.querySelector('h2[aria-live]').textContent,
    message: [...document.querySelectorAll('.message h3')].map(h => h.textContent),
    recovery: [...document.querySelectorAll('.message button')].map(b => b.textContent.trim()),
    input: document.querySelector('input[name=q]').value,
    chips: [...document.querySelectorAll('.chips button')].map(b => b.getAttribute('aria-label')),
  }));
  hold = false;
  await page.getByRole('button', { name: 'Try again' }).focus();
  await page.keyboard.press('Enter');
  await page.clock.runFor(500);
  await page.waitForFunction(() => !document.querySelector('h2[aria-live]').textContent.includes('Searching') &&
    !document.body.textContent.includes('Search is unavailable'), null, { timeout: 10000 });
  const after = await page.evaluate(() => ({ heading: document.querySelector('h2[aria-live]').textContent,
    ids: [...document.querySelectorAll('article.result')].map(a => a.getAttribute('data-tender-id')),
    input: document.querySelector('input[name=q]').value, address: location.search }));
  await context.close();
  return { scenario: 'timeout', query, requests: requests.map(u => u.replace(BASE, '')), shown, after };
}

(async () => {
  const browser = await chromium.launch();
  try {
    let out;
    if (SCENARIO === 'layout-desktop') out = await layout(browser, 1280, 800, false);
    else if (SCENARIO === 'layout-phone') out = await layout(browser, 390, 844, false);
    else if (SCENARIO === 'layout-phone-hindi') out = await layout(browser, 320, 640, true);
    else if (SCENARIO === 'keyboard-first') out = await keyboard(browser, 1);
    else if (SCENARIO === 'keyboard-third') out = await keyboard(browser, 3);
    else if (SCENARIO === 'timing') out = await timing(browser, 0);
    else if (SCENARIO === 'timing-delayed') out = await timing(browser, 2500);
    else if (SCENARIO === 'timeout-en') out = await timeout(browser, 'q=building');
    else if (SCENARIO === 'timeout-hi') out = await timeout(browser, 'q=' + encodeURIComponent('भवन') + '&district=Darbhanga');
    else throw new Error('unknown scenario ' + SCENARIO);
    process.stdout.write(JSON.stringify(out) + '\n');
  } finally {
    await browser.close();
  }
})().catch(error => { process.stderr.write(String(error && error.stack || error) + '\n'); process.exit(1); });
