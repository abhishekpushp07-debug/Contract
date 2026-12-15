import test from 'node:test';
import assert from 'node:assert/strict';
import { GET as feedRoute } from '../app/api/v1/feed/route.ts';
import { findTender, makeCatalogue, parseQuery, search as archive } from '../lib/search.ts';
import { FEED_ENTRIES, feedTenders, feedTitle, feedUpdated, parseFeed, renderAtom } from '../lib/feed.ts';
import { feedHref } from '../lib/export-link.ts';

const nit = findTender('bsbccl-nit04-2026')!;
const tender = (id: string, extra: Record<string, unknown> = {}) => ({ ...nit, id, aliases: [], ...extra }) as typeof nit;
const lot = (title: string, extra: Record<string, unknown> = {}) => ({ ...nit.lots[0], id: 'L1', title, state: 'Bihar', district: 'Patna', workDistricts: undefined,
  deadline: '2026-12-30T17:00', timeZone: 'IST' as const, estimate: 1234567, ...extra });
const get = (qs: string, origin = 'http://localhost', headers: Record<string, string> = {}) =>
  Promise.resolve(feedRoute(new Request(origin + '/api/v1/feed' + qs, { headers })));
const refused = (qs: string) => assert.throws(() => parseFeed(new URLSearchParams(qs)), /./, qs);
const opts = { origin: 'https://example.org', selfPath: '/api/v1/feed?format=atom', title: 'Open tenders', updated: '2026-12-12T00:00:00Z', id: 'urn:contract:feed:atom?' };

// A minimal well-formedness check: balanced tags, only the five predefined entities, no invalid characters.
function wellFormed(text: string) {
  assert.ok(!/[\u0000-\u0008\u000B\u000C\u000E-\u001F￾￿]/.test(text));
  const stack: string[] = [];
  const body = text.replace(/^<\?xml[^>]*\?>\n/, '');
  for (const m of body.matchAll(/<(\/?)([A-Za-z][\w:-]*)((?:\s+[\w:-]+="[^"<>]*")*)\s*(\/?)>|[^<]+/g)) {
    if (m[2] === undefined) { assert.ok(!/&(?!(?:amp|lt|gt|quot|apos);)/.test(m[0]) && !m[0].includes('>'), 'text ' + m[0]); continue; }
    for (const a of m[3].matchAll(/="([^"]*)"/g)) assert.ok(!/&(?!(?:amp|lt|gt|quot|apos);)/.test(a[1]), 'attribute');
    if (m[4]) continue;
    if (m[1]) assert.equal(stack.pop(), m[2]); else stack.push(m[2]);
  }
  assert.deepEqual(stack, []);
  assert.equal(body.replace(/<[^>]*>|[^<]+/g, '').length, 0, 'every character is inside a tag or text');
}

test('parseFeed: same refusals as the export, format must be atom exactly once', () => {
  for (const q of ['format=atom&q=road', 'format=atom&ids=a', 'format=atom&cursor=1.x', 'format=atom&bogus=1', 'format=atom&sort=value',
    '', 'state=Bihar', 'format=csv', 'format=ndjson', 'format=atom&format=atom', 'format=ATOM']) refused(q);
  const ok = parseFeed(new URLSearchParams('state=Bihar&format=atom&district=Patna'));
  assert.equal(ok.format, 'atom');
  assert.equal(ok.canonical, 'atom?district=Patna&state=Bihar');
  assert.equal(ok.query.state, 'Bihar');
});

test('feed ordering: issued desc, ties by checked desc then id, undated last', () => {
  const t = (id: string, issued?: string, checked?: string) => tender(id, { issued, checked, lots: [lot(id)] });
  const cat = makeCatalogue([t('d', '2026-01-01', '2026-01-02T00:00:00Z'), t('b', '2026-03-01', '2026-03-02T00:00:00Z'), t('a', '2026-03-01', '2026-03-02T00:00:00Z'),
    t('c', '2026-03-01', '2026-03-03T00:00:00Z'), t('z', undefined, '2026-05-01T00:00:00Z'), t('y', undefined, '2026-04-01T00:00:00Z'), t('x', undefined, undefined)], '2026-12-12');
  assert.deepEqual(feedTenders(cat.search, parseQuery(new URLSearchParams())).tenders.map(x => x.id), ['c', 'a', 'b', 'd', 'z', 'y', 'x']);
});

test('feed cap is 50 and one search with all=true is made', () => {
  const many = makeCatalogue(Array.from({ length: 60 }, (_, i) => tender('t' + String(i).padStart(2, '0'), { issued: `2026-02-${String(i % 28 + 1).padStart(2, '0')}`, lots: [lot('n' + i)] })), '2026-12-12');
  let calls = 0; const seen: (boolean | undefined)[] = [];
  const counted = (q: ReturnType<typeof parseQuery>, all?: boolean) => (calls++, seen.push(all), many.search(q, all));
  const { tenders } = feedTenders(counted, parseQuery(new URLSearchParams()));
  assert.equal(FEED_ENTRIES, 50);
  assert.equal(tenders.length, 50);
  assert.equal(calls, 1);
  assert.deepEqual(seen, [true]);
});

test('exact Atom for two tenders', () => {
  const a = tender('a-1', { title: 'Whole', issued: '2026-12-01', checked: '2026-12-11T20:00:46+00:00', buyer: 'Roads Dept', category: 'Works', lots: [lot('Road repair')] });
  const b = tender('b-2', { title: 'Two lots', issued: undefined, checked: 'bad', buyer: 'Water & Co', category: 'Supply', lots: [lot('One', { id: 'L9', district: undefined, estimate: undefined, deadline: undefined }), lot('Two', { id: 'L2' })] });
  const xmlText = renderAtom([a, b], { ...opts, title: 'Open tenders · Bihar', id: 'urn:contract:feed:atom?state=Bihar', selfPath: '/api/v1/feed?format=atom&state=Bihar' });
  assert.equal(xmlText, `<?xml version="1.0" encoding="UTF-8"?>
<feed xmlns="http://www.w3.org/2005/Atom">
<id>urn:contract:feed:atom?state=Bihar</id>
<title>Open tenders · Bihar</title>
<updated>2026-12-12T00:00:00Z</updated>
<link rel="self" href="https://example.org/api/v1/feed?format=atom&amp;state=Bihar"/>
<rights>District areas from PIN codes: GeoNames (CC BY 4.0)</rights>
<entry>
<id>urn:contract:tender:a-1</id>
<title>Road repair</title>
<link rel="alternate" href="https://example.org/?tender=a-1&amp;lot=L1"/>
<updated>2026-12-11T20:00:46+00:00</updated>
<published>2026-12-01T00:00:00Z</published>
<author><name>Roads Dept</name></author>
<category term="Works"/>
<summary type="text">Roads Dept · Bihar · Patna · closes 30 Dec 2026 · 17:00 IST · estimate ₹12,34,567</summary>
</entry>
<entry>
<id>urn:contract:tender:b-2</id>
<title>Two lots</title>
<link rel="alternate" href="https://example.org/?tender=b-2&amp;lot=L9"/>
<updated>2026-12-12T00:00:00Z</updated>
<author><name>Water &amp; Co</name></author>
<category term="Supply"/>
<summary type="text">Water &amp; Co · Bihar</summary>
</entry>
</feed>
`);
  wellFormed(xmlText);
});

test('escaping and invalid characters; hostile title stays well-formed', () => {
  const hostile = '<script>&"\'</script>\u0001a￾b￿c\ud800d\tok';
  const t = tender('h', { title: hostile, buyer: hostile, category: hostile, issued: '2026-12-01', lots: [lot(hostile)] });
  const text = renderAtom([t], { ...opts, title: hostile });
  assert.ok(text.includes('&lt;script&gt;&amp;&quot;&apos;&lt;/script&gt;abcd\tok'));
  assert.ok(!text.includes('<script>') && !text.includes('\u0001') && !text.includes('￾'));
  wellFormed(text);
});

test('relative links when the origin is empty; feed id has no host', async () => {
  const t = tender('r', { issued: '2026-12-01', lots: [lot('R')] });
  const text = renderAtom([t], { ...opts, origin: '' });
  assert.ok(text.includes('<link rel="self" href="/api/v1/feed?format=atom"/>'));
  assert.ok(text.includes('<link rel="alternate" href="/?tender=r&amp;lot=L1"/>'));
  const body = await (await get('?format=atom&state=Bihar', 'https://tenders.example.org')).text();
  const id = body.match(/<id>([^<]*)<\/id>/)![1];
  assert.equal(id, 'urn:contract:feed:atom?state=Bihar');
  assert.ok(!id.includes('example.org') && !id.includes('http'));
  assert.ok(body.includes('href="https://tenders.example.org/api/v1/feed?format=atom&amp;state=Bihar"'));
  wellFormed(body);
});

test('title and updated rules', () => {
  assert.equal(feedTitle(parseQuery(new URLSearchParams('state=Bihar&district=Patna'))), 'Open tenders · Bihar · Patna');
  assert.equal(feedTitle({}), 'Open tenders');
  const ts = [tender('a', { checked: '2026-12-01T00:00:00Z' }), tender('b', { checked: '2026-12-05T00:00:00Z' }), tender('c', { checked: 'junk' })];
  assert.equal(feedUpdated(ts, '2026-12-09', '2026-12-10T01:00:00Z'), '2026-12-10T01:00:00Z');
  assert.equal(feedUpdated(ts, '2026-12-09'), '2026-12-05T00:00:00Z');
  assert.equal(feedUpdated([], '2026-12-09'), '2026-12-09T00:00:00Z');
});

test('route: Atom type, attribution, CORS, 304, 400', async () => {
  const r = await get('?format=atom');
  assert.equal(r.status, 200);
  assert.equal(r.headers.get('Content-Type'), 'application/atom+xml; charset=utf-8');
  assert.equal(r.headers.get('X-Attribution'), 'District areas from PIN codes: GeoNames (CC BY 4.0)');
  assert.equal(r.headers.get('Access-Control-Allow-Origin'), '*');
  const tag = r.headers.get('ETag')!;
  const text = await r.text();
  wellFormed(text);
  assert.ok((text.match(/<entry>/g) ?? []).length === Math.min(50, archive(parseQuery(new URLSearchParams())).total));
  const again = await get('?format=atom', 'http://localhost', { 'If-None-Match': tag });
  assert.equal(again.status, 304);
  assert.equal(again.headers.get('Access-Control-Allow-Origin'), '*');
  const bad = await get('?format=atom&q=road');
  assert.equal(bad.status, 400);
  assert.equal(bad.headers.get('Access-Control-Allow-Origin'), '*');
});

test('feedHref follows the export link rules', () => {
  assert.equal(feedHref({ state: 'Bihar' }, 3, false), '/api/v1/feed?format=atom&state=Bihar');
  assert.equal(feedHref({ q: 'road' }, 3, false), undefined);
  assert.equal(feedHref({}, 3, true), undefined);
  assert.equal(feedHref({}, 0, false), undefined);
});
