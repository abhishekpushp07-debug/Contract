import test from 'node:test';
import assert from 'node:assert/strict';
import { GET as exportRoute } from '../app/api/v1/export/route.ts';
import { search as archive, findTender, makeCatalogue, parseQuery } from '../lib/search.ts';
import { keptExports, keptLength, limits, produce, parseExport, publicOrigin, columns } from '../lib/export.ts';
import { exportHref, ndjsonHref, feedHref } from '../lib/export-link.ts';
import { discover } from './support/render.mts';

const get = (qs: string, origin = 'http://localhost', headers: Record<string, string> = {}) =>
  Promise.resolve(exportRoute(new Request(origin + '/api/v1/export' + qs, { headers })));
const header = columns.join(',');

// A small RFC 4180 reader: quoted fields, doubled quotes, CRLF.
function parseCsv(text: string) {
  const rows: string[][] = []; let row: string[] = [], field = '', quoted = false;
  for (let i = 0; i < text.length; i++) {
    const c = text[i];
    if (quoted) { if (c === '"') { if (text[i + 1] === '"') { field += '"'; i++; } else quoted = false; } else field += c; }
    else if (c === '"') quoted = true;
    else if (c === ',') { row.push(field); field = ''; }
    else if (c === '\r' && text[i + 1] === '\n') { row.push(field); rows.push(row); row = []; field = ''; i++; }
    else field += c;
  }
  assert.ok(field === '' && row.length === 0, 'ends with CRLF');
  return rows;
}
const csv = async (qs: string, origin?: string) => {
  const r = await get(qs, origin);
  assert.equal(r.status, 200, qs);
  const bytes = new Uint8Array(await r.arrayBuffer());
  assert.deepEqual([...bytes.slice(0, 3)], [0xEF, 0xBB, 0xBF], 'BOM');
  return { r, rows: parseCsv(new TextDecoder('utf-8', { ignoreBOM: true }).decode(bytes).slice(1)) };
};
const all = (query: string) => {
  let n = 0, cursor: string | undefined; const ids: string[] = [];
  do {
    const page = archive({ ...parseQuery(new URLSearchParams(query)), cursor });
    for (const t of page.items) for (const l of t.lots) { n++; ids.push(t.id + '/' + l.id); }
    cursor = page.next ?? undefined;
  } while (cursor);
  return { n, ids };
};
const place = (() => {
  const { districts } = archive(parseQuery(new URLSearchParams()));
  const d = districts.find(x => archive(parseQuery(new URLSearchParams({ state: x.state, district: x.district }))).total > 0)!;
  return d;
})();
const qs = new URLSearchParams({ state: place.state, district: place.district }).toString();

test('CSV: header, one row per lot, count equals the search, filename', async () => {
  const { r, rows } = await csv('?format=csv&' + qs);
  assert.equal(rows[0].join(','), header);
  const want = all(qs);
  assert.equal(rows.length - 1, want.n);
  assert.equal(r.headers.get('X-Row-Count'), String(want.n));
  assert.deepEqual(rows.slice(1).map(x => x[0] + '/' + x[1]), want.ids);
  assert.equal(r.headers.get('Content-Type'), 'text/csv; charset=utf-8');
  const asOf = archive({}).asOf;
  const slug = (s: string) => s.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-|-$/g, '');
  assert.equal(r.headers.get('Content-Disposition'), `attachment; filename="tenders-${slug(place.state)}-${slug(place.district)}-${asOf}.csv"`);
  assert.equal((await get('?format=csv')).headers.get('Content-Disposition'), `attachment; filename="tenders-all-${asOf}.csv"`);
  assert.equal(r.headers.get('X-Attribution'), 'District areas from PIN codes: GeoNames (CC BY 4.0)');
});

test('permalinks use the origin of the request', async () => {
  for (const origin of ['http://a.example', 'https://example.org']) {
    const { rows } = await csv('?format=csv&' + qs, origin);
    assert.ok(rows.length > 1);
    for (const row of rows.slice(1)) assert.ok(row[2].startsWith(origin + '/?tender='), row[2]);
  }
  // A loopback host (the server talking to itself) gives relative links, never http://localhost/...
  const { rows } = await csv('?format=csv&' + qs, 'http://localhost');
  for (const row of rows.slice(1)) assert.ok(row[2].startsWith('/?tender='), row[2]);
});

const nit = findTender('bsbccl-nit04-2026')!;
const synthetic = (titles: string[], lots = 1) => makeCatalogue(titles.map((title, i) => ({ ...nit, id: 'x' + i, aliases: [],
  lots: Array.from({ length: lots }, (_, j) => ({ ...nit.lots[0], id: 'L' + j, title, state: 'Alpha', district: 'One', workDistricts: undefined, notes: ['a, b', 'c'] })) })), '2026-12-12');
const run = (cat: ReturnType<typeof synthetic>, qs: string) => {
  const p = parseExport(new URLSearchParams(qs));
  return produce(cat.search, p.query, p.canonical, p.format, 'https://example.org');
};

test('quoting round-trips and the formula guard applies to text cells', () => {
  const cat = synthetic(['Road, "Phase 1"\nNorth', '=SUM(A1)', '-1+2', '@x', 'plain']);
  const rows = parseCsv(run(cat, 'format=csv').body.slice(1));
  const titles = rows.slice(1).map(r => r[4]).sort();
  assert.deepEqual(titles, ['\'-1+2', "'=SUM(A1)", "'@x", 'Road, "Phase 1"\nNorth', 'plain'].sort());
  assert.ok(rows.slice(1).every(r => r[18 - 1] === 'a, b | c'));
  // Numbers and dates are not text cells.
  const row = rows[1];
  assert.match(row[columns.indexOf('estimate_inr')], /^\d+$/);
  assert.match(row[columns.indexOf('issued')], /^\d{4}-/);
});

test('NDJSON: same rows in the same order, numbers as numbers, absent as null', async () => {
  const c = await csv('?format=csv&' + qs);
  const r = await get('?format=ndjson&' + qs);
  assert.equal(r.headers.get('Content-Type'), 'application/x-ndjson; charset=utf-8');
  assert.match(r.headers.get('Content-Disposition')!, /\.ndjson"$/);
  const lines = (await r.text()).split('\n');
  assert.equal(lines.pop(), '');
  const objs = lines.map(l => JSON.parse(l));
  assert.equal(objs.length, c.rows.length - 1);
  assert.deepEqual(objs.map(o => o.tender_id + '/' + o.lot_id), c.rows.slice(1).map(x => x[0] + '/' + x[1]));
  assert.deepEqual(Object.keys(objs[0]), [...columns]);
  assert.ok(objs.every(o => o.estimate_inr === null || typeof o.estimate_inr === 'number'));
});

test('refusals: 400 for personal, paging, unknown and bad format; 413 above the limit', async () => {
  for (const q of ['?format=csv&q=road', '?format=csv&ids=a', '?format=csv&cursor=12.x', '?format=csv&bogus=1', '?format=csv&sort=value',
    '', '?format=xml', '?format=csv&format=csv', '?format=csv&format=ndjson', '?state=Bihar']) {
    const r = await get(q);
    assert.equal(r.status, 400, q);
    assert.equal(r.headers.get('Access-Control-Allow-Origin'), '*');
    assert.ok((await r.json()).error);
  }
  const was = limits.rows;
  try {
    limits.rows = 2;
    const r = await get('?format=ndjson&emdMin=0');
    assert.equal(r.status, 413);
    assert.ok((await r.json()).error);
    assert.throws(() => run(synthetic(['a', 'b'], 2), 'format=csv'));
    assert.equal(run(synthetic(['a'], 2), 'format=csv').count, 2);
  } finally { limits.rows = was; }
  assert.equal(limits.rows, 50000);
});

test('ETag, 304, CORS and X-Row-Count', async () => {
  const r = await get('?format=ndjson&' + qs);
  const tag = r.headers.get('ETag')!;
  assert.ok(tag);
  assert.equal(r.headers.get('Access-Control-Allow-Origin'), '*');
  assert.match(r.headers.get('Access-Control-Expose-Headers')!, /ETag, X-Edition, X-Edition-Source, X-Edition-Refresh/);
  assert.match(r.headers.get('Cache-Control')!, /^public/);
  assert.equal(r.headers.get('X-Row-Count'), String((await r.text()).split('\n').length - 1));
  const again = await get('?format=ndjson&' + qs, 'http://localhost', { 'If-None-Match': tag });
  assert.equal(again.status, 304);
  assert.equal(again.headers.get('Access-Control-Allow-Origin'), '*');
});

test('memo: a repeat runs no search, unknown states are not kept, at most 64 are kept', () => {
  const cat = synthetic(['a', 'b']);
  let calls = 0;
  const search = (q: Parameters<typeof cat.search>[0], all?: boolean) => (calls++, cat.search(q, all));
  const go = (qs: string) => { const p = parseExport(new URLSearchParams(qs)); return produce(search, p.query, p.canonical, p.format, 'https://example.org'); };
  const first = go('format=csv&state=Alpha');
  const spent = calls;
  assert.ok(spent > 0);
  assert.equal(go('format=csv&state=Alpha'), first);
  assert.equal(calls, spent);
  assert.equal(keptExports(search), 1);
  for (let i = 0; i < 100; i++) assert.equal(go('format=csv&state=Nowhere' + i).count, 0);
  assert.equal(keptExports(search), 1, 'unknown states are answered, not kept');
  for (let i = 0; i < 100; i++) go('format=csv&state=Alpha&estimateMin=' + i);
  assert.equal(keptExports(search), 64);
  const spent2 = calls;
  go('format=csv&state=Alpha&estimateMin=99');
  assert.equal(calls, spent2, 'newest kept');
  go('format=csv&state=Alpha');
  assert.ok(calls > spent2, 'oldest was evicted');
});

test('UI: the Export menu carries the filters; absent with q, saved, or no results', () => {
  const results = archive(parseQuery(new URLSearchParams({ state: place.state, district: place.district })));
  const landing = { place: { state: place.state, district: place.district }, results };
  const html = discover({ initial: archive({}), statePaths: {}, landing });
  const link = html.match(/<a[^>]*download[^>]*>CSV \(spreadsheet\)<\/a>/)?.[0] ?? '';
  assert.match(link, /download/);
  const href = new URL(link.match(/href="([^"]+)"/)![1].replaceAll('&amp;', '&'), 'http://x');
  assert.equal(href.pathname, '/api/v1/export');
  assert.deepEqual([...href.searchParams], [['format', 'csv'], ['state', place.state], ['district', place.district]]);
  const empty = discover({ initial: archive({}), statePaths: {}, landing: { place: landing.place, results: { ...results, total: 0, items: [] } } });
  assert.doesNotMatch(empty, /Export/);
  assert.equal(exportHref({ state: 'Bihar', q: 'road' }, 5, false), undefined);
  assert.equal(exportHref({ state: 'Bihar', q: '  ' }, 5, false), '/api/v1/export?format=csv&state=Bihar');
  assert.equal(exportHref({ state: 'Bihar' }, 5, true), undefined);
  assert.equal(exportHref({ state: 'Bihar' }, 0, false), undefined);
});

test('UI: Export is one details disclosure holding the CSV, NDJSON and Atom links', () => {
  const results = archive(parseQuery(new URLSearchParams({ state: place.state })));
  const html = discover({ initial: archive({}), statePaths: {}, landing: { place: { state: place.state, district: '' }, results } });
  const menu = html.match(/<details class="export-menu">[\s\S]*?<\/details>/)?.[0] ?? '';
  assert.match(menu, /<summary aria-label="Export these tenders"[^>]*>[\s\S]*Export<\/summary>/);
  const links = [...menu.matchAll(/<a ([^>]*)>([^<]*)<\/a>/g)].map(m => [m[2], m[1].match(/href="([^"]+)"/)![1].replaceAll('&amp;', '&')]);
  const sel = '&state=' + encodeURIComponent(place.state);
  assert.deepEqual(links, [['CSV (spreadsheet)', '/api/v1/export?format=csv' + sel], ['NDJSON (programs)', '/api/v1/export?format=ndjson' + sel],
    ['Atom feed (subscribe)', '/api/v1/feed?format=atom' + sel]]);
  assert.doesNotMatch(html, /Download CSV/);
});

test('export links: ndjson and feed follow the csv rules', () => {
  const p = { state: 'Bihar', district: 'Patna', sort: 'value' };
  assert.equal(ndjsonHref(p, 5, false), '/api/v1/export?format=ndjson&state=Bihar&district=Patna');
  assert.equal(feedHref(p, 5, false), '/api/v1/feed?format=atom&state=Bihar&district=Patna');
  for (const f of [ndjsonHref, feedHref]) {
    assert.equal(f({ state: 'Bihar', q: 'road' }, 5, false), undefined);
    assert.equal(f({ state: 'Bihar' }, 5, true), undefined);
    assert.equal(f({ state: 'Bihar' }, 0, false), undefined);
  }
});

test('memo: the bodies kept stay within the byte bound; a body over a quarter of it is never kept', () => {
  const cat = synthetic(['a', 'b']);
  const search = (q: Parameters<typeof cat.search>[0], all?: boolean) => cat.search(q, all);
  const go = (qs: string) => { const p = parseExport(new URLSearchParams(qs)); return produce(search, p.query, p.canonical, p.format, 'https://example.org'); };
  const was = limits.bytes;
  try {
    const one = go('format=csv&state=Alpha').body.length;
    limits.bytes = one * 3;  // room for three such bodies
    for (let i = 0; i < 10; i++) go('format=csv&state=Alpha&estimateMin=' + i);
    assert.ok(keptLength(search) <= limits.bytes, 'within the byte bound');
    assert.ok(keptExports(search) <= 3);
    limits.bytes = one * 3 + 1;  // a quarter of it is less than one body
    const big = (q: Parameters<typeof cat.search>[0], all?: boolean) => cat.search(q, all);
    const p = parseExport(new URLSearchParams('format=csv&state=Alpha'));
    produce(big, p.query, p.canonical, p.format, 'https://example.org');
    assert.equal(keptExports(big), 0, 'too large to keep');
  } finally { limits.bytes = was; }
  assert.equal(limits.bytes, 64 * 1024 * 1024);
});

test('the permalink origin: forwarded headers first, never a loopback or malformed host, no fixed domain', () => {
  const req = (url: string, headers: Record<string, string> = {}) => new Request(url, { headers });
  assert.equal(publicOrigin(req('http://127.0.0.1:3000/api/v1/export', { host: 'tenders.example', 'x-forwarded-proto': 'https' })), 'https://tenders.example');
  assert.equal(publicOrigin(req('http://127.0.0.1:3000/x', { host: '127.0.0.1:3000', 'x-forwarded-host': 'Site.Example, proxy.internal', 'x-forwarded-proto': 'https, http' })), 'https://site.example');
  assert.equal(publicOrigin(req('http://127.0.0.1:3000/x', { host: '127.0.0.1:3000' })), '', 'loopback gives relative links');
  assert.equal(publicOrigin(req('http://localhost:3000/x')), '');
  assert.equal(publicOrigin(req('http://a.example/x', { host: 'evil.example/path' })), '', 'malformed host');
  assert.equal(publicOrigin(req('http://a.example/x', { 'x-forwarded-proto': 'javascript' })), 'http://a.example', 'unknown scheme ignored');
  assert.equal(publicOrigin(req('https://b.example:8443/x')), 'https://b.example:8443');
});
