import test from 'node:test';
import assert from 'node:assert/strict';
import { GET as manifestRoute } from '../app/api/v1/manifest/route.ts';
import { GET as statesRoute } from '../app/api/v1/states/route.ts';
import { search as archive, makeCatalogue, parseQuery, findTender } from '../lib/search.ts';
import { manifest, manifestCounts, endpoints } from '../lib/manifest.ts';

const exposed = 'ETag, X-Edition, X-Edition-Source, X-Edition-Refresh';
const call = (path = 'manifest', headers: Record<string, string> = {}) =>
  Promise.resolve(manifestRoute(new Request('http://localhost/api/v1/' + path, { headers })));
const walk = (search: typeof archive) => {
  let tenders = 0, lots = 0, cursor: string | undefined;
  do {
    const page = search({ ...parseQuery(new URLSearchParams()), cursor });
    tenders = page.total;
    for (const t of page.items) lots += t.lots.length;
    cursor = page.next ?? undefined;
  } while (cursor);
  return { tenders, lots };
};

test('the manifest has the documented shape and counts equal the ordinary reads', async () => {
  const res = await call();
  assert.equal(res.status, 200);
  const body = await res.json();
  assert.deepEqual(Object.keys(body), ['schema', 'schemaVersion', 'site', 'asOf', 'edition', 'counts', 'endpoints', 'ids', 'attribution']);
  assert.equal(body.schema, '/schema/tender-v1.json');
  assert.equal(body.schemaVersion, 1);
  assert.equal(body.asOf, archive(parseQuery(new URLSearchParams())).asOf);
  const walked = walk(archive);
  assert.ok(walked.lots > walked.tenders, 'the sample has multi-lot tenders, so lots and tenders differ');
  assert.deepEqual(body.counts, { tenders: walked.tenders, lots: walked.lots, states: (await (await statesRoute(new Request('http://localhost/api/v1/states'))).json()).states.length });
  assert.deepEqual(body.endpoints.map((e: { path: string }) => e.path),
    ['/api/v1/tenders', '/api/v1/tenders/{id}', '/api/v1/tenders/{id}/card', '/api/v1/buyers', '/api/v1/states', '/api/v1/districts', '/api/v1/export', '/api/v1/feed', '/api/v1/completeness', '/api/v1/manifest']);
  assert.ok(body.endpoints.every((e: { description: string }) => e.description));
  assert.match(body.ids, /gepnic-<portal code>/);
  assert.ok(body.attribution.some((a: string) => a.includes('GeoNames (CC BY 4.0)') && a.includes('https://www.geonames.org/')));
  assert.ok(findTender(body.counts.tenders ? archive(parseQuery(new URLSearchParams())).items[0].id : '')); // ids in the manifest rules point at real reads
});

test('archive mode names no edition and sends no edition labels', async () => {
  const res = await call();
  assert.equal((await res.json()).edition, null);
  assert.equal(res.headers.get('X-Edition'), null);
});

test('an edition is named with its refresh state', () => {
  const cat = makeCatalogue([findTender('bsbccl-nit04-2026')!], '2026-12-12');
  const base = { digest: 'abc', source: 'live' as const, refreshFailed: false };
  assert.deepEqual(manifest(cat.search, { ...base, generatedAt: '2026-12-14T06:00:00Z' }).edition, { digest: 'abc', source: 'live', generatedAt: '2026-12-14T06:00:00Z', refresh: 'ok' });
  assert.deepEqual(manifest(cat.search, base).edition, { digest: 'abc', source: 'live', refresh: 'ok' });
  assert.equal(manifest(cat.search, { ...base, refreshFailed: true })!.edition!.refresh, 'failed');
  assert.equal(manifest(cat.search, { ...base, stale: true })!.edition!.refresh, 'stale');
});

test('ETag, 304 and CORS', async () => {
  const first = await call();
  assert.equal(first.headers.get('Access-Control-Allow-Origin'), '*');
  assert.equal(first.headers.get('Access-Control-Expose-Headers'), exposed);
  assert.equal(first.headers.get('Access-Control-Allow-Credentials'), null);
  const again = await call('manifest', { 'If-None-Match': first.headers.get('ETag')! });
  assert.equal(again.status, 304);
  assert.equal(again.headers.get('Access-Control-Allow-Origin'), '*');
});

test('any parameter is refused', async () => {
  for (const qs of ['?x=1', '?state=Bihar', '?q=a&q=b']) {
    const r = await call('manifest' + qs);
    assert.equal(r.status, 400, qs);
    assert.equal(r.headers.get('Access-Control-Allow-Origin'), '*');
    assert.equal((await r.json()).error, 'Unexpected or repeated search parameter');
  }
});

test('counts are kept per edition: a repeat runs no search', () => {
  const nit = findTender('bsbccl-nit04-2026')!;
  const cat = makeCatalogue([nit, { ...nit, id: 'copy-1', aliases: [] }], '2026-12-12');
  let calls = 0;
  const search = (q: ReturnType<typeof parseQuery>, all?: boolean) => (calls++, cat.search(q, all));
  const first = manifestCounts(search);
  const spent = calls;
  assert.ok(spent > 0);
  assert.equal(first.tenders, 2);
  assert.equal(first.lots, nit.lots.length * 2);
  manifest(search); manifest(search);
  assert.equal(manifestCounts(search), first);
  assert.equal(calls, spent, 'a repeat runs no search');
  assert.deepEqual(manifestCounts((q: ReturnType<typeof parseQuery>, all?: boolean) => cat.search(q, all)), first, 'another edition counts afresh to the same numbers');
  assert.equal(endpoints.length, 10);
});
