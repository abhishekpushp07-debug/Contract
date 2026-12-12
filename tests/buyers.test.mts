import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import {
  findTender, makeCatalogue, parseBuyerQuery, parseQuery, QueryError, search, searchBuyers,
} from '../lib/search.ts';

const nit = findTender('bsbccl-nit04-2026')!;
const asOf = '2026-12-12';
const buyerQuery = (buyer: string) => parseQuery(new URLSearchParams({ buyer }));

test('name lookup covers every page, counts invitations once and round-trips through the exact filter', () => {
  let result = searchBuyers({});
  const names = new Set<string>();
  let count = 0;
  for (;;) {
    assert.ok(result.items.length <= 12);
    for (const row of result.items) {
      assert.ok(!names.has(row.name));
      names.add(row.name);
      const matches = search(buyerQuery(row.name));
      assert.equal(matches.total, row.count);
      assert.ok(matches.items.every(t => t.buyer === row.name));
      count += row.count;
    }
    if (!result.next) break;
    result = searchBuyers({ cursor: result.next });
  }
  assert.equal(result.total, names.size);
  assert.equal(count, search({}).total);
});

test('suggestions search listed names only and keep similar universities, offices and spellings separate', () => {
  const labels = ['Hill University', 'Hill University, West', 'Hill University West', 'Hill University WEST',
    'Hill University of Law', 'Hill University · East office', 'नगर निगम, पश्चिम', 'R & D + Works'];
  const records = labels.map((buyer, i) => ({ ...nit, id: 'u' + i, buyer, aliases: ['Other College'] }));
  const catalogue = makeCatalogue([...records, { ...records[1], id: 'repeat' }], asOf);
  const names = catalogue.searchBuyers({ q: 'WEST, univ' });
  assert.equal(names.total, 3);
  assert.deepEqual(names.items[0], { name: labels[1], count: 2 });
  assert.equal(catalogue.searchBuyers({ q: 'नगर निगम' }).items[0].name, labels[6]);
  for (const q of ['Other College', 'museum', 'Saharsa', '***']) {
    assert.equal(catalogue.searchBuyers({ q }).total, 0);
  }
  for (const record of records) {
    const result = catalogue.search(buyerQuery(record.buyer));
    assert.equal(result.total, record.id === 'u1' ? 2 : 1);
    assert.ok(result.items.every(item => item.buyer === record.buyer));
  }
  for (const buyer of ['Hill', 'hill university', 'Hill  University', 'Other College']) {
    assert.equal(catalogue.search(buyerQuery(buyer)).total, 0);
  }
});

test('buyer, saved IDs, reference and lot filters constrain the same invitation and work', () => {
  const other = { ...nit, id: 'same-ref', buyer: 'Other office' };
  const catalogue = makeCatalogue([nit, other], asOf);
  const selection = { buyer: nit.buyer, q: nit.reference, category: nit.category, state: 'Bihar',
    district: 'Saharsa', amended: true, ids: [nit.id, other.id] };
  const result = catalogue.search({ ...selection, sort: 'value' });
  assert.equal(result.total, 1);
  assert.equal(result.items[0].id, nit.id);
  assert.equal(result.items[0].matchedLotId, '02');
  assert.equal(result.items[0].lots.length, 2);
  for (const change of [{ ids: [] }, { ids: [other.id] }, { category: 'Other' }, { district: 'Darbhanga' },
    { q: 'madrasa' }, { state: 'Karnataka' }, { buyer: 'Unknown' }]) {
    assert.equal(catalogue.search({ ...selection, ...change }).total, 0);
  }
});

test('both kinds of cursor stay bound to their endpoint, filter and edition', () => {
  const records = Array.from({ length: 39 }, (_, i) => ({
    ...nit, id: 'trial-' + i, buyer: 'School ' + (i < 26 ? i % 2 : i),
  }));
  const catalogue = makeCatalogue(records, asOf);
  const other = makeCatalogue(records, '2026-12-13');
  const previous = JSON.stringify([catalogue.revision, '', null, null, null, false, 'relevance', null]);
  const oldCursor = '12.' + createHash('sha256').update(previous).digest('base64url').slice(0, 20);
  assert.equal(catalogue.search({ cursor: oldCursor }).items[0].id, records[12].id);
  const buyer = 'School 0';
  const q = 'school';
  const first = catalogue.searchBuyers({ q });
  const cursor = first.next!;
  assert.ok(cursor);
  const last = catalogue.searchBuyers({ q, cursor });
  assert.equal(first.items.length, 12);
  assert.equal(last.items.length, 3);
  assert.equal(last.next, null);
  assert.equal(new Set([...first.items, ...last.items].map(v => v.name)).size, 15);
  assert.deepEqual(makeCatalogue([...records].reverse(), asOf).searchBuyers({ q }).items, first.items);
  assert.throws(() => catalogue.searchBuyers({ cursor }), QueryError);
  assert.throws(() => catalogue.searchBuyers({ cursor, q: 's' }), QueryError);
  assert.throws(() => other.searchBuyers({ q, cursor }), QueryError);
  assert.throws(() => catalogue.search({ cursor, buyer }), QueryError);
  const next = catalogue.search({ buyer }).next!;
  assert.ok(next);
  assert.equal(catalogue.search({ buyer, cursor: next }).items.length, 1);
  assert.throws(() => catalogue.search({ buyer: 'School 1', cursor: next }), QueryError);
  assert.throws(() => catalogue.search({ cursor: next }), QueryError);
  assert.throws(() => catalogue.searchBuyers({ q, cursor: next }), QueryError);
});

test('invalid names, repeated parameters and unsupported lookup filters fail closed', () => {
  for (const qs of ['buyer=a&buyer=b', 'buyer=x%00y', 'buyer=' + 'x'.repeat(257)]) {
    assert.throws(() => parseQuery(new URLSearchParams(qs)), QueryError);
  }
  for (const qs of ['ids=x', 'buyer=foo', 'q=a&q=b', 'q=x%0Ay', 'q=' + 'x'.repeat(257), 'cursor=a&cursor=b']) {
    assert.throws(() => parseBuyerQuery(new URLSearchParams(qs)), QueryError);
  }
  for (const buyer of [' ', 'x\ny', 'x'.repeat(257)]) {
    assert.throws(() => makeCatalogue([{ ...nit, buyer }], asOf), /Invalid/);
  }
});
