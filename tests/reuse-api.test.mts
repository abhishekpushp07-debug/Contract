import test from 'node:test';
import assert from 'node:assert/strict';
import { GET as tenders } from '../app/api/v1/tenders/route.ts';
import { GET as buyers } from '../app/api/v1/buyers/route.ts';
import { GET as states } from '../app/api/v1/states/route.ts';
import { GET as districts } from '../app/api/v1/districts/route.ts';

const exposed = 'ETag, X-Edition, X-Edition-Source, X-Edition-Refresh';
const call = (route: (r: Request) => Response | Promise<Response>, path: string, headers: Record<string, string> = {}) =>
  Promise.resolve(route(new Request('http://localhost/api/v1/' + path, { headers })));
const cors = (r: Response) => [...r.headers.keys()].filter(k => k.toLowerCase().startsWith('access-control-'));

test('public replies and their 304s carry CORS', async () => {
  for (const [route, path] of [[tenders, 'tenders'], [buyers, 'buyers'], [states, 'states'], [districts, 'districts?state=Bihar']] as const) {
    const first = await call(route, path);
    assert.equal(first.status, 200, path);
    assert.equal(first.headers.get('Access-Control-Allow-Origin'), '*', path);
    assert.equal(first.headers.get('Access-Control-Expose-Headers'), exposed, path);
    assert.equal(first.headers.get('Access-Control-Allow-Credentials'), null);
    const again = await call(route, path, { 'If-None-Match': first.headers.get('ETag')! });
    assert.equal(again.status, 304, path);
    assert.equal(again.headers.get('Access-Control-Allow-Origin'), '*', path);
    assert.equal(again.headers.get('Access-Control-Expose-Headers'), exposed, path);
  }
});

test('a batch by ids or a text search is readable cross-origin and stays private, no-store (L11.03)', async () => {
  const id = (await (await call(tenders, 'tenders')).json()).items[0].id;
  for (const [route, path] of [[tenders, 'tenders?ids=' + id], [tenders, 'tenders?q=road'], [buyers, 'buyers?q=public']] as const) {
    const r = await call(route, path);
    assert.equal(r.status, 200, path);
    assert.equal(r.headers.get('Cache-Control'), 'private, no-store', path);
    assert.equal(r.headers.get('Access-Control-Allow-Origin'), '*', path);
    assert.equal(r.headers.get('Access-Control-Allow-Credentials'), null, path);
    assert.equal(r.headers.get('ETag') !== null, true, path);
  }
});

test('public errors are readable cross-origin and no OPTIONS handler exists', async () => {
  const bad = await call(tenders, 'tenders?bogus=1');
  assert.equal(bad.status, 400);
  assert.equal(bad.headers.get('Access-Control-Allow-Origin'), '*');
  assert.equal((await import('../app/api/v1/tenders/route.ts') as Record<string, unknown>).OPTIONS, undefined);
});

const facet = async (qs: string) => (await (await call(tenders, 'tenders' + qs)).json());

test('states list equals the tenders totals, ordered by count then name', async () => {
  const res = await call(states, 'states');
  assert.equal(res.status, 200);
  const body = await res.json();
  assert.deepEqual(Object.keys(body), ['asOf', 'states']);
  const all = await facet('');
  assert.equal(body.asOf, all.asOf);
  assert.ok(body.states.length > 0);
  for (const { state, open } of body.states) {
    assert.equal(open, (await facet('?state=' + encodeURIComponent(state))).total, state);
    assert.ok(open > 0);
  }
  const listed = new Set(body.states.map((r: { state: string }) => r.state));
  for (const s of all.states as string[]) {
    if ((await facet('?state=' + encodeURIComponent(s))).total > 0) assert.ok(listed.has(s), s);
  }
  const expected = [...body.states].sort((a, b) => b.open - a.open || a.state.localeCompare(b.state, 'en'));
  assert.deepEqual(body.states, expected);
});

test('states refuses any parameter', async () => {
  for (const qs of ['?x=1', '?state=Bihar', '?q=a&q=b']) {
    const r = await call(states, 'states' + qs);
    assert.equal(r.status, 400, qs);
    assert.equal((await r.json()).error, 'Unexpected or repeated search parameter');
  }
});

test('districts equal the tenders facet for the state, counted inside it', async () => {
  const all = await facet('');
  const withDistricts = [...new Set((all.districts as { state: string }[]).map(d => d.state))];
  assert.ok(withDistricts.length > 0);
  for (const state of withDistricts) {
    const body = await (await call(districts, 'districts?state=' + encodeURIComponent(state))).json();
    const f = await facet('?state=' + encodeURIComponent(state));
    assert.deepEqual(Object.keys(body), ['asOf', 'state', 'districts']);
    assert.equal(body.state, state);
    assert.deepEqual(body.districts.map((d: { district: string }) => d.district), f.districts.map((d: { district: string }) => d.district), state);
    const own = (all.districts as { state: string; district: string }[]).filter(d => d.state === state).map(d => d.district);
    assert.deepEqual(body.districts.map((d: { district: string }) => d.district), own, state);
    for (const { district, open } of body.districts) {
      assert.equal(open, (await facet(`?state=${encodeURIComponent(state)}&district=${encodeURIComponent(district)}`)).total, district);
      assert.ok(open > 0 && open <= (f.total as number));
    }
  }
});

test('districts: unknown state is empty, missing or repeated state is refused', async () => {
  const unknown = await call(districts, 'districts?state=Atlantis');
  assert.equal(unknown.status, 200);
  assert.deepEqual((await unknown.json()).districts, []);
  for (const qs of ['', '?state=', '?state=Bihar&state=Bihar', '?state=Bihar&state=Assam', '?state=Bihar&x=1', '?x=1'])
    assert.equal((await call(districts, 'districts' + qs)).status, 400, qs);
});

test('a district name shared by two states is counted inside each state only', async () => {
  const { findTender, makeCatalogue, parseQuery } = await import('../lib/search.ts');
  const { districtCounts, stateCounts } = await import('../lib/reuse.ts');
  const nit = findTender('bsbccl-nit04-2026')!;
  const mk = (id: string, state: string, district: string) => ({ ...nit, id, aliases: [],
    lots: nit.lots.map(l => ({ ...l, state, district, workDistricts: undefined })) });
  const cat = makeCatalogue([mk('p1', 'Alpha', 'Shared'), mk('p2', 'Alpha', 'Shared'), mk('p3', 'Beta', 'Shared'),
    mk('p4', 'Beta', 'Solo')], '2026-12-12');
  const search = (q: ReturnType<typeof parseQuery>, all?: boolean) => cat.search(q, all);
  assert.deepEqual(districtCounts(search, 'Alpha').districts, [{ district: 'Shared', open: 2 }]);
  assert.deepEqual(districtCounts(search, 'Beta').districts, [{ district: 'Shared', open: 1 }, { district: 'Solo', open: 1 }]);
  assert.deepEqual(districtCounts(search, 'Nowhere').districts, []);
  assert.deepEqual(stateCounts(search).states, [{ state: 'Alpha', open: 2 }, { state: 'Beta', open: 2 }]);
});

test('counts are kept per edition: a repeat costs no search, an unknown state is never kept', async () => {
  const { findTender, makeCatalogue, parseQuery } = await import('../lib/search.ts');
  const { districtCounts, keptDistricts, stateCounts } = await import('../lib/reuse.ts');
  const nit = findTender('bsbccl-nit04-2026')!;
  const mk = (id: string, state: string, district: string) => ({ ...nit, id, aliases: [],
    lots: nit.lots.map(l => ({ ...l, state, district, workDistricts: undefined })) });
  const cat = makeCatalogue([mk('k1', 'Alpha', 'One'), mk('k2', 'Beta', 'Two')], '2026-12-12');
  let calls = 0;
  const search = (q: ReturnType<typeof parseQuery>, all?: boolean) => (calls++, cat.search(q, all));
  const first = stateCounts(search), alpha = districtCounts(search, 'Alpha');
  const spent = calls;
  assert.ok(spent > 0);
  assert.equal(stateCounts(search), first);
  assert.equal(districtCounts(search, 'Alpha'), alpha);
  assert.equal(calls, spent, 'a repeat runs no search');
  for (let i = 0; i < 50; i++) assert.deepEqual(districtCounts(search, 'Nowhere ' + i).districts, []);
  assert.equal(keptDistricts(search), 1, 'only a listed state is kept');
  const other = (q: ReturnType<typeof parseQuery>, all?: boolean) => cat.search(q, all);
  assert.notEqual(stateCounts(other), first, 'another edition counts afresh');
  assert.deepEqual(stateCounts(other), first);
});
