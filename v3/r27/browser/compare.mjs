// R27 opt-in observation of the archive build: API pages against rendered cards.
// Usage: node v3/r27/browser/compare.mjs http://127.0.0.1:3127  (prints one JSON object)
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const { chromium } = require('playwright');

const base = process.argv[2];
if (!/^http:\/\/127\.0\.0\.1:\d+$/.test(base || '')) throw new Error('Pass the local server origin');

async function api(path) {
  const res = await fetch(base + path);
  return { status: res.status, type: res.headers.get('content-type'), body: await res.text() };
}

async function apiPages(query) {
  const pages = [];
  let cursor = null;
  do {
    const sep = query ? '&' : '';
    const res = await api('/api/v1/tenders?' + query + (cursor ? sep + 'cursor=' + encodeURIComponent(cursor) : ''));
    const page = JSON.parse(res.body);
    pages.push(page.items.map(t => {
      const lot = t.lots.find(l => l.id === t.matchedLotId) || t.lots[0];
      return { id: t.id, reference: t.reference, title: t.title, buyer: t.buyer,
               deadline: lot.status ? null : (lot.deadline || null), checked: t.checked || null };
    }));
    cursor = page.next;
  } while (cursor && pages.length < 5);
  return pages;
}

async function cards(page) {
  return page.$$eval('article.result', nodes => nodes.map(n => ({
    id: n.getAttribute('data-tender-id'),
    reference: n.querySelector('.reference')?.textContent ?? null,
    title: n.querySelector('h3 span')?.textContent ?? null,
    buyer: n.querySelector('.buyer')?.textContent ?? null,
    deadline: n.querySelector('.deadline time')?.getAttribute('datetime') ?? null,
    checked: n.querySelector('.last-check time')?.getAttribute('datetime') ?? null,
  })));
}

async function walk(browser, path, viewport, swapSecondPage = false) {
  const context = await browser.newContext({ viewport });
  const page = await context.newPage();
  const seen = [];
  if (swapSecondPage) {
    await page.route(/\/api\/v1\/tenders\?.*cursor=/, async route => {
      const response = await route.fetch();
      const body = await response.json();
      [body.items[0], body.items[1]] = [body.items[1], body.items[0]];
      seen.push(body.items.slice(0, 2).map(t => t.id));
      await route.fulfill({ response, json: body });
    });
  }
  await page.goto(base + path, { waitUntil: 'networkidle' });
  await page.waitForSelector('article.result');
  const first = await cards(page);
  const more = page.locator('button.load-more');
  let all = first;
  if (await more.count()) {
    await more.click();
    await page.waitForFunction(n => document.querySelectorAll('article.result').length > n, first.length);
    all = await cards(page);
  }
  await context.close();
  return { first, all, swapped: seen };
}

const same = (a, b) => JSON.stringify(a) === JSON.stringify(b);
const browser = await chromium.launch();
try {
  const desktop = { width: 1280, height: 900 }, phone = { width: 390, height: 844 };
  const out = {};
  // R27.21: one API page on two layouts.
  const apiBuilding = await apiPages('q=building');
  const d = await walk(browser, '/?q=building', desktop);
  const p = await walk(browser, '/?q=building', phone);
  out.r27_21 = { api_page1: apiBuilding[0].map(r => r.id), desktop: d.first.map(c => c.id), phone: p.first.map(c => c.id) };
  out.r27_21.equal = same(out.r27_21.desktop, out.r27_21.phone) && same(out.r27_21.desktop, out.r27_21.api_page1);
  // R27.25: browse across two pages, then swap two tied records on API page two.
  const apiBrowse = await apiPages('');
  const plain = await walk(browser, '/', desktop);
  const swapped = await walk(browser, '/', desktop, true);
  const expectedSwap = apiBrowse.flat();
  const n = apiBrowse[0].length;
  [expectedSwap[n], expectedSwap[n + 1]] = [expectedSwap[n + 1], expectedSwap[n]];
  out.r27_25 = {
    api_pages: apiBrowse.map(pg => pg.map(r => r.id)),
    cards_match_api: same(plain.all, apiBrowse.flat()),
    swapped_pair: swapped.swapped[0] || null,
    tied_deadline: [apiBrowse[1][0].deadline, apiBrowse[1][1].deadline],
    swapped_cards_follow_api: same(swapped.all, expectedSwap),
    page_one_unchanged: same(swapped.all.slice(0, n), plain.all.slice(0, n)),
    mismatches: plain.all.map((c, i) => same(c, apiBrowse.flat()[i]) ? null : i).filter(i => i !== null),
  };
  // Exit: one query across two pages, website against API.
  out.exit = { query: 'q=building', api_pages: apiBuilding.map(pg => pg.map(r => r.id)),
    website: d.all.map(c => c.id), fields_equal: same(d.all, apiBuilding.flat()),
    phone_fields_equal: same(p.all, apiBuilding.flat()) };
  // API pocket probes on the same build.
  const v2 = await api('/api/v2/tenders?q=building');
  const tabs = await api('/api/v1/tenders?q=' + encodeURIComponent('\tमदरसा  निर्माण\t'));
  const spaces = await api('/api/v1/tenders?q=' + encodeURIComponent('  मदरसा  निर्माण  '));
  const plainHi = await api('/api/v1/tenders?q=' + encodeURIComponent('मदरसा निर्माण'));
  const reversed = await api('/api/v1/tenders?issuedFrom=2026-05-01&issuedTo=2026-04-01&estimateMin=500&estimateMax=100');
  const twoDistricts = await api('/api/v1/tenders?district=Patna&district=Darbhanga');
  const tracking = await api('/api/v1/tenders?district=Patna&utm_source=r27-synthetic');
  const pageSize = await api('/api/v1/tenders?limit=13');
  const empty = await api('/api/v1/tenders?q=r27zzsynthetic');
  const badId = await api('/api/v1/tenders/' + encodeURIComponent('bad id<x>'));
  const ids = r => r.status === 200 ? JSON.parse(r.body).items.map(t => t.id) : null;
  out.api = {
    unsupported_version: { status: v2.status, type: v2.type, json: v2.type?.includes('json') ?? false },
    hindi_tabs: { status: tabs.status, body: tabs.status === 200 ? ids(tabs) : tabs.body },
    hindi_spaces: { status: spaces.status, ids: ids(spaces) }, hindi_plain: ids(plainHi),
    reversed_both: { status: reversed.status, body: reversed.body },
    two_districts: { status: twoDistricts.status, body: twoDistricts.body },
    tracking_key: { status: tracking.status, body: tracking.body },
    page_size_param: { status: pageSize.status, body: pageSize.body },
    empty_page: (() => { const b = JSON.parse(empty.body); return { status: empty.status, total: b.total, mode: b.mode, asOf: b.asOf, keys: Object.keys(b).sort() }; })(),
    malformed_detail: { status: badId.status, body: badId.body },
  };
  console.log(JSON.stringify(out));
} finally {
  await browser.close();
}
