import test from 'node:test';
import assert from 'node:assert/strict';
import directory from '../public/portals.json' with { type: 'json' };
import {
  parsePortalQuery, portalChoices, portalPath, PortalQueryError, searchPortals
} from '../lib/portals.ts';
import { GET } from '../app/api/v1/portals/route.ts';

const parse = (query: string) => parsePortalQuery(new URLSearchParams(query));
const get = (query: string, tag?: string) => GET(new Request('https://example.invalid/api/v1/portals?' + query,
  { headers: tag ? { 'If-None-Match': tag } : {} }));

test('blank searches preserve the directory order and public fields, punctuation-only searches match nothing', async () => {
  const all = { asOf: directory.asOf, total: directory.entries.length, items: directory.entries };
  assert.deepEqual(searchPortals(), all);
  assert.deepEqual(await get('q=+++&area=&group=+&sector=').json(), all);
  for (const q of ['***', ' — ', '#?', '。']) {
    assert.deepEqual(searchPortals({ q }), { asOf: directory.asOf, total: 0, items: [] });
  }
});

test('all choices round-trip and combinations restrict the same portal', () => {
  for (const [key, labels] of Object.entries(portalChoices)) {
    for (const value of labels) {
      const url = new URL(portalPath({ [key]: value }), 'https://example.invalid');
      assert.equal(url.pathname, '/portals');
      const result = searchPortals(parsePortalQuery(url.searchParams));
      const expected = directory.entries.filter(p => key === 'area' ? p.area === value :
        key === 'group' ? p.kind === value : p.tags.includes(value));
      assert.ok(expected.length);
      assert.deepEqual(result.items, expected);
      assert.equal(result.total, expected.length);
    }
  }
  const selected = parse('area=+india+&sector=RAILWAYS&group=sector&q=ireps');
  assert.deepEqual(selected, { area: 'India', sector: 'Railways', group: 'Sector', q: 'ireps' });
  assert.deepEqual(searchPortals(selected).items.map(p => p.id), ['ireps']);
  for (const patch of [{ area: 'Bihar' }, { sector: 'Coal' }, { group: 'District' }, { q: 'CPPP' }]) {
    assert.equal(searchPortals({ ...selected, ...patch }).total, 0);
  }
});

test('search combines terms across labels, names and domains, keeping separate pages on one host', () => {
  const query = { area: 'Bihar', group: 'District', q: 'darbhanga.nic.in' };
  assert.deepEqual(searchPortals(query).items.map(p => p.id).sort(),
    ['district-br-darbhanga', 'district-br-darbhanga-archive']);
  assert.equal(searchPortals({ ...query, q: 'ArCHive Darbhanga' }).total, 1);
  assert.equal(searchPortals({ q: 'Transport  ＩＲＥＰＳ  e-procurement' }).items[0].id, 'ireps');
  assert.equal(searchPortals({ q: 'STQC_Certificate' }).total, 0);
  const text = 'R&D + works #2';
  assert.equal(parse(portalPath({ q: text }).split('?')[1]).q, text);
  assert.equal(portalPath({ q: '   ' }), '/portals');
});

test('unknown values match nothing and invalid parameters return uncached 400 responses', async () => {
  for (const field of ['area', 'sector', 'group']) {
    const response = get(field + '=unlisted');
    assert.equal(response.status, 200);
    assert.equal((await response.json()).total, 0);
  }
  const bad = ['cursor=a', 'kind=Sector', '__proto__=India', 'constructor=x', 'q=x%0Ay', 'area=%00', 'group=%7F'];
  for (const key of ['q', 'area', 'sector', 'group']) {
    const limit = key === 'q' ? 160 : 100;
    assert.equal(get(key + '=' + 'a'.repeat(limit)).status, 200);
    bad.push(key + '=' + 'a'.repeat(limit + 1), key + '=&' + key + '=x');
  }
  for (const query of bad) {
    assert.throws(() => parse(query), PortalQueryError);
    const response = get(query);
    assert.equal(response.status, 400);
    assert.equal(response.headers.get('Cache-Control'), 'no-store');
    assert.ok((await response.json()).error);
  }
});

test('responses with free text stay private even with matching ETags', async () => {
  const group = get('group=State');
  assert.equal(group.status, 200);
  assert.deepEqual(await group.json(), searchPortals({ group: 'State' }));
  assert.equal(group.headers.get('Cache-Control'), 'public, max-age=0, must-revalidate');
  assert.equal(get('group=State', group.headers.get('ETag')!).status, 304);
  const search = get('q=IREPS');
  assert.equal(search.headers.get('Cache-Control'), 'private, no-store');
  assert.equal(get('q=IREPS', search.headers.get('ETag')!).status, 200);
  assert.deepEqual(await search.json(), searchPortals({ q: 'IREPS' }));
});
