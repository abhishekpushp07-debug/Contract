import test from 'node:test';
import assert from 'node:assert/strict';
import { findTender, makeCatalogue, parseBuyerQuery, QueryError, searchBuyers as bundled } from '../lib/search.ts';
import { buyerQuery } from '../lib/buyer-query.ts';
import { GET } from '../app/api/v1/buyers/route.ts';
import type { Tender } from '../lib/catalogue.ts';

const nit = findTender('bsbccl-nit04-2026')!;
const mk = (id: string, buyer: string, state: string): Tender =>
  ({ ...nit, id, buyer, aliases: [], lots: nit.lots.map(l => ({ ...l, state })) });
const records = [
  ...['a1', 'a2'].map(id => mk(id, 'X', 'A')), mk('a3', 'Y', 'A'),
  ...['b1', 'b2', 'b3'].map(id => mk(id, 'Z', 'B')), mk('b4', 'X', 'B'),
];
const cat = makeCatalogue(records, '2026-12-12');
const ask = (qs: string) => cat.searchBuyers(parseBuyerQuery(new URLSearchParams(qs)));
const rows = (qs: string) => ask(qs).items;

test('state lists only that state\'s buyers with counts inside it', () => {
  assert.deepEqual(rows('state=A'), [{ name: 'X', count: 2 }, { name: 'Y', count: 1 }]);
  assert.deepEqual(rows('state=B'), [{ name: 'Z', count: 3 }, { name: 'X', count: 1 }]);
  assert.deepEqual(rows(''), [{ name: 'X', count: 3 }, { name: 'Z', count: 3 }, { name: 'Y', count: 1 }]);
  assert.equal(ask('state=A').total, 2);
  assert.deepEqual(rows('state=A&q=y'), [{ name: 'Y', count: 1 }]);
  assert.deepEqual(rows('state=Nowhere'), []);
});

test('unstated output is unchanged and parser refusals are as before', () => {
  assert.deepEqual(parseBuyerQuery(new URLSearchParams('q=x')), { scope: undefined, q: 'x', state: undefined, cursor: undefined });
  for (const qs of ['state=A&state=B', 'state=A&state=A', 'bogus=1', 'state=A&bogus=1', 'state=' + 'x'.repeat(101), 'state=A%00'])
    assert.throws(() => parseBuyerQuery(new URLSearchParams(qs)), QueryError, qs);
  assert.ok(bundled({}).total > 0);
});

test('cursors are bound to the state', () => {
  const many = makeCatalogue(Array.from({ length: 30 }, (_, i) => mk('m' + i, 'Buyer ' + String(i).padStart(2, '0'), i % 2 ? 'A' : 'B')).concat(
    Array.from({ length: 30 }, (_, i) => mk('n' + i, 'Other ' + String(i).padStart(2, '0'), i % 2 ? 'A' : 'B'))), '2026-12-12');
  const q = (qs: string) => many.searchBuyers(parseBuyerQuery(new URLSearchParams(qs)));
  const first = q('state=A');
  assert.ok(first.next);
  assert.ok(q('state=A&cursor=' + first.next).items.length);
  assert.throws(() => q('state=B&cursor=' + first.next), QueryError);
  assert.throws(() => q('cursor=' + first.next), QueryError);
  const global = q('');
  assert.throws(() => q('state=A&cursor=' + global.next), QueryError);
});

test('replay gives identical JSON and the route keeps its shape', async () => {
  const a = JSON.stringify(ask('state=A')), b = JSON.stringify(ask('state=A'));
  assert.equal(a, b);
  assert.deepEqual(Object.keys(ask('state=A')), ['items', 'total', 'next', 'asOf']);
  const res = await GET(new Request('http://x/api/v1/buyers?state=Bihar'));
  assert.equal(res.status, 200);
  assert.deepEqual(Object.keys(await res.json()), ['items', 'total', 'next', 'asOf']);
  assert.equal((await GET(new Request('http://x/api/v1/buyers?state=A&state=B'))).status, 400);
  assert.equal((await GET(new Request('http://x/api/v1/buyers?bogus=1'))).status, 400);
});

test('the picker URL carries the selected state', () => {
  assert.equal(buyerQuery({ q: '', cursor: '', scope: '', state: 'Bihar' }), 'state=Bihar');
  assert.equal(buyerQuery({ q: 'pw', cursor: '12.x', scope: 'national', state: 'Bihar' }), 'q=pw&cursor=12.x&scope=national&state=Bihar');
  assert.equal(buyerQuery({ q: '', cursor: '', scope: '', state: '' }), '');
  assert.equal(buyerQuery({ q: '', cursor: '', scope: '' }), '');
});

test('the department picker builds its URL with the selected state', async () => {
  const { readFileSync } = await import('node:fs');
  const src = readFileSync(new URL('../app/discovery.tsx', import.meta.url), 'utf8');
  assert.match(src, /buyerQuery\(\{ q: term\.trim\(\), cursor, scope: selectedScope, state \}\)/);
  assert.match(src, /<DepartmentPicker value=\{buyer\} scope=\{scope\} state=\{state\}/);
});
