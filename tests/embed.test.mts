import test from 'node:test';
import assert from 'node:assert/strict';
import { GET as cardRoute } from '../app/api/v1/tenders/[id]/card/route.ts';
import { cardHtml, cardOf } from '../lib/embed.ts';
import { attribution } from '../lib/export.ts';
import { rupees } from '../lib/cards.ts';
import { findTender } from '../lib/search.ts';

const nit = findTender('bsbccl-nit04-2026')!;
const lot = (id: string, extra: Record<string, unknown> = {}) => ({ ...nit.lots[0], id, title: 'Road ' + id, state: 'Bihar', district: 'Patna', workDistricts: undefined,
  deadline: '2026-12-30T17:00', timeZone: 'IST' as const, estimate: 12345678, emd: 246913, status: undefined, notes: [], evidence: [], ...extra });
const tender = (lots = [lot('L1'), lot('L2')], extra: Record<string, unknown> = {}) =>
  ({ ...nit, id: 't-1', title: 'Whole', buyer: 'Roads Dept', category: 'Works', division: undefined, source: 'https://example.gov.in/n', checked: '2026-12-11T20:00:46+00:00', lots, ...extra }) as typeof nit;

test('cardOf: default lot, chosen lot, unknown lot', () => {
  assert.equal(cardOf(tender(), undefined, '')!.lot, 'L1');
  assert.equal(cardOf(tender(), 'L2', '')!.title, 'Road L2');
  assert.equal(cardOf(tender(), 'nope', ''), undefined);
});

test('cardOf: money, deadline, permalink, nulls', () => {
  const c = cardOf(tender(), undefined, 'https://example.org')!;
  assert.equal(c.estimate, '₹1,23,45,678');
  assert.equal(c.emd, '₹2,46,913');
  assert.equal(rupees(1234.5), '₹1,234.5');
  assert.equal(c.closes, '30 Dec 2026 · 17:00 IST');
  assert.equal(c.closesAt, '2026-12-30T17:00');
  assert.equal(c.permalink, 'https://example.org/?tender=t-1&lot=L1');
  assert.equal(c.source, 'https://example.gov.in/n');
  assert.equal(c.checked, '12 Dec 2026, 01:30 IST');
  assert.equal(c.attribution, null);
  assert.equal(c.division, null);
  assert.equal(cardOf(tender(), undefined, '')!.permalink, '/?tender=t-1&lot=L1');
  const bare = cardOf(tender([lot('L1', { deadline: undefined, estimate: undefined, emd: undefined, state: undefined, district: undefined })], { checked: undefined }), undefined, '')!;
  assert.deepEqual([bare.closes, bare.closesAt, bare.estimate, bare.emd, bare.state, bare.district, bare.checked, bare.status], Array(8).fill(null));
  assert.equal(cardOf(tender([lot('L1', { status: 'withdrawn' })]), undefined, '')!.status, 'withdrawn');
});

test('cardOf: attribution only with a PIN note', () => {
  const pin = "District Patna: from the work item's PIN code 800001 (PIN areas © GeoNames, CC BY 4.0).";
  assert.equal(cardOf(tender([lot('L1', { notes: [pin] })]), undefined, '')!.attribution, attribution);
  assert.equal(cardOf(tender([lot('L1', { notes: ['Estimated value as published on the portal.'] })]), undefined, '')!.attribution, null);
});

test('cardHtml: exact fragment', () => {
  const html = cardHtml(cardOf(tender(), undefined, 'https://example.org')!, 'buildpay');
  const font = 'system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif';
  const muted = 'color:#9aa0a6;font-size:13px;line-height:1.4;';
  const small = 'margin-top:8px;color:#9aa0a6;font-size:11px;';
  assert.equal(html, [
    `<article style="box-sizing:border-box;max-width:420px;padding:16px;border:1px solid #2b2f36;border-radius:8px;background:#121417;color:#e8eaed;font-family:${font};font-size:15px;line-height:1.45;">`,
    '<h3 style="margin:0 0 6px;font-size:17px;line-height:1.3;color:#e8eaed;">Road L1</h3>',
    `<p style="margin:0;${muted}">Roads Dept</p>`,
    `<p style="margin:0;${muted}">Works</p>`,
    `<p style="margin:0;${muted}">Patna, Bihar</p>`,
    '<p style="margin:0;margin-top:8px;">Closes 30 Dec 2026 · 17:00 IST</p>',
    '<p style="margin:0;">Estimate ₹1,23,45,678 · EMD ₹2,46,913</p>',
    '<p style="margin:12px 0 0;"><a href="https://example.org/?tender=t-1&amp;lot=L1" target="_blank" rel="noopener" style="color:#5eead4;">View tender</a></p>',
    `<p style="margin:0;${small}">Source: Roads Dept · via buildpay · checked 12 Dec 2026, 01:30 IST</p>`,
    '</article>',
  ].join('\n'));
});

test('cardHtml: hostile text is escaped; null lines are left out', () => {
  const evil = `<img src=x onerror=alert(1)>"'&`;
  const html = cardHtml(cardOf(tender([lot('L1', { title: evil })], { buyer: evil }), undefined, '')!, evil);
  assert.ok(!html.includes('<script') && !html.includes('<img') && ![...html.matchAll(/<[^>]*>/g)].some(([tag]) => /\son\w+\s*=/i.test(tag)));
  assert.ok(html.includes('&lt;img src=x onerror=alert(1)&gt;&quot;&#39;&amp;'));
  const bare = cardHtml(cardOf(tender([lot('L1', { deadline: undefined, estimate: undefined, emd: undefined, state: undefined, district: undefined })], { checked: undefined }), undefined, '')!, 's');
  assert.ok(!/Closes|Estimate|EMD|checked|null|undefined|Not published/.test(bare));
  assert.ok(bare.includes('Source: Roads Dept · via s</p>'));
});

const get = (id: string, qs = '', headers: Record<string, string> = {}) =>
  Promise.resolve(cardRoute(new Request('http://localhost/api/v1/tenders/' + id + '/card' + qs, { headers }), { params: Promise.resolve({ id }) }));
const id = nit.id;

test('route: json by default, html with CSP and nosniff, CORS, 304', async () => {
  const json = await get(id);
  assert.equal(json.status, 200);
  assert.match(json.headers.get('Content-Type')!, /^application\/json/);
  assert.equal(json.headers.get('Access-Control-Allow-Origin'), '*');
  const body = await json.json();
  assert.equal(body.id, id);
  assert.equal(body.lot, nit.lots[0].id);
  assert.equal((await (await get(id, '?format=json')).json()).id, id);
  const html = await get(id, '?format=html');
  assert.equal(html.headers.get('Content-Type'), 'text/html; charset=utf-8');
  assert.equal(html.headers.get('Content-Security-Policy'), "default-src 'none'; style-src 'unsafe-inline'; img-src 'none'");
  assert.equal(html.headers.get('X-Content-Type-Options'), 'nosniff');
  assert.equal(html.headers.get('Access-Control-Allow-Origin'), '*');
  assert.match(await html.text(), /^<article /);
  const tag = html.headers.get('ETag')!;
  assert.equal((await get(id, '?format=html', { 'If-None-Match': tag })).status, 304);
  assert.equal((await get(id, '', { 'If-None-Match': json.headers.get('ETag')! })).status, 304);
  const last = nit.lots.at(-1)!.id;
  assert.equal((await (await get(id, '?lot=' + encodeURIComponent(last))).json()).lot, last);
});

test('route: refusals', async () => {
  for (const qs of ['?format=xml', '?format=', '?format=json&format=html', '?format=html&format=html', '?lot=a&lot=b', '?lot=', '?lot=%20', '?lot=a%00b', '?lot=' + 'x'.repeat(129)]) {
    assert.equal((await get(id, qs)).status, 400, qs);
  }
  const t = await get('no-such-tender');
  assert.equal(t.status, 404);
  assert.equal((await t.json()).error, 'Unknown tender in this archive');
  const l = await get(id, '?lot=no-such-lot');
  assert.equal(l.status, 404);
  assert.equal((await l.json()).error, 'Unknown lot in this invitation');
});
