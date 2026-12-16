import test from 'node:test';
import assert from 'node:assert/strict';
import { parseQuery, makeCatalogue, findTender, QueryError } from '../lib/search.ts';
import { watchQuery } from '../lib/watches.ts';
import { parseAmount, formatAmount, presetFor, presetBounds, valuePresets, customLabel } from '../lib/amounts.ts';

const nit = findTender('bsbccl-nit04-2026')!;
// id, issued, estimate, deadline
const row = (id: string, issued: string | undefined, estimate: number | undefined, deadline: string | undefined, checked?: string) =>
  ({ ...nit, id, reference: 'R-' + id, issued, checked, lots: [{ ...nit.lots[0], deadline, estimate }] });
const rows = [
  row('a', '2026-05-02', 500, '2026-09-01T10:00', '2026-05-03T00:00:00Z'),
  row('b', '2026-05-02', 0, '2026-07-01T10:00', '2026-05-04T00:00:00Z'),
  row('c', '2026-04-01', undefined, undefined),
  row('d', undefined, 9000, '2026-12-01T10:00'),
  row('e', '2026-06-01', 70, undefined),
  row('f', '2026-05-02', 500, '2026-08-01T10:00', '2026-05-03T00:00:00Z'),
];
const cat = makeCatalogue(rows, '2026-12-12');
const order = (sort: string) => cat.search(parseQuery(new URLSearchParams('sort=' + sort)), true).items.map(t => t.id);

test('oldest: issued asc, undated last, then checked desc, then id', () => {
  assert.deepEqual(order('oldest'), ['c', 'b', 'a', 'f', 'e', 'd']);
  assert.deepEqual(order('newest'), ['e', 'b', 'a', 'f', 'c', 'd']);
});
test('time-left: deadline desc, unknown last; deadline unchanged', () => {
  assert.deepEqual(order('time-left').slice(0, 4), ['d', 'a', 'f', 'b']);
  assert.deepEqual(order('time-left').slice(4).sort(), ['c', 'e']);
  assert.deepEqual(order('deadline').slice(0, 4), ['b', 'f', 'a', 'd']);
  assert.deepEqual(order('deadline').slice(4).sort(), ['c', 'e']);
});
test('value and value-low: unknown last both ways, a recorded zero is a value', () => {
  assert.deepEqual(order('value'), ['d', 'a', 'f', 'e', 'b', 'c']);
  assert.deepEqual(order('value-low'), ['b', 'e', 'a', 'f', 'd', 'c']);
});
test('sort values: old ones parse, unknown ones are rejected', () => {
  for (const s of ['relevance', 'newest', 'value', 'deadline', 'oldest', 'time-left', 'value-low']) {
    assert.equal(parseQuery(new URLSearchParams('sort=' + s)).sort, s);
  }
  for (const s of ['lowest', 'value_low', 'VALUE', 'time-left-x']) {
    assert.throws(() => parseQuery(new URLSearchParams('sort=' + s)), QueryError);
  }
});
test('watches accept the new sort values', () => {
  for (const s of ['value-low', 'time-left', 'oldest']) assert.ok(watchQuery({ q: 'road', sort: s }));
  assert.throws(() => watchQuery({ q: 'road', sort: 'random' }));
});

test('amount parsing', () => {
  const ok: [string, string][] = [['50 lakh', '5000000'], ['50 L', '5000000'], ['50l', '5000000'], ['1.5 crore', '15000000'],
    ['1.5 cr', '15000000'], ['2 Cr', '20000000'], ['₹ 2 CRORE', '20000000'], ['₹1,25,000', '125000'], ['125000', '125000'],
    ['1,25,000.50', '125000.50'], ['0.25 lakh', '25000'], ['12.5', '12.5'], ['1,50,00,000', '15000000'], ['2 lakhs', '200000']];
  for (const [input, out] of ok) assert.equal(parseAmount(input), out, input);
  for (const bad of ['', 'abc', '1,25,00', '12,34,5678', '1.5.2 cr', '-5 lakh', '5 million', '1.123456 lakh', '0.00000001 cr', '1e5', 'lakh', '5 lakh crore'])
    assert.equal(parseAmount(bad), undefined, bad);
});
test('amount labels use Indian units', () => {
  assert.equal(formatAmount(1000000), '₹10 lakh');
  assert.equal(formatAmount(15000000), '₹1.5 crore');
  assert.equal(formatAmount(10000000), '₹1 crore');
  assert.equal(formatAmount(125000), '₹1.25 lakh');
  assert.equal(formatAmount(1000000000), '₹100 crore');
  assert.equal(formatAmount(12345678), '₹1,23,45,678');
  assert.equal(formatAmount(99999), '₹99,999');
  assert.equal(formatAmount('250'), '₹250');
});
test('value presets map to and from the min/max parameters', () => {
  assert.equal(valuePresets.length, 7);
  for (const p of valuePresets) {
    const b = presetBounds(p.id);
    assert.equal(b.estimateMin, p.min ?? ''); assert.equal(b.estimateMax, p.max ?? '');
    assert.equal(presetFor(b.estimateMin, b.estimateMax), p.id);
  }
  assert.deepEqual(presetBounds(''), { estimateMin: '', estimateMax: '' });
  assert.equal(presetFor('', ''), '');
  assert.equal(presetFor('', '1000000.00'), 'to-10l');
  assert.equal(presetFor('1000000000', ''), 'over-100cr');
  assert.equal(presetFor('5', ''), 'custom');
  assert.equal(presetFor('1000000', '1000000'), 'custom');
  assert.equal(customLabel('1500000', '2500000'), 'Custom: ₹15 lakh – ₹25 lakh');
  assert.equal(customLabel('150000', ''), 'Custom: ₹1.5 lakh and above');
  assert.equal(customLabel('', '15000000'), 'Custom: up to ₹1.5 crore');
});
