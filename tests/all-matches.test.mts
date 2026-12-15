import test from 'node:test';
import assert from 'node:assert/strict';
import { findTender, makeCatalogue, parseQuery, search as archive } from '../lib/search.ts';
import { rowsFor } from '../lib/export.ts';
import { manifestCounts } from '../lib/manifest.ts';

// L11.05: a download or a count asks once for every match instead of walking every page.
const nit = findTender('bsbccl-nit04-2026')!;
const many = makeCatalogue(Array.from({ length: 61 }, (_, i) => ({ ...nit, id: 'm' + i, aliases: [], title: nit.title + ' ' + i,
  lots: nit.lots.map(l => ({ ...l, state: i % 3 ? 'Alpha' : 'Beta', district: 'D' + (i % 4), workDistricts: undefined })) })), '2026-12-12');

function walk(search: typeof many.search, qs: string) {
  const ids: string[] = [];
  let cursor: string | undefined;
  do {
    const page = search({ ...parseQuery(new URLSearchParams(qs)), cursor });
    ids.push(...page.items.map(t => t.id + '/' + t.matchedLotId));
    cursor = page.next ?? undefined;
  } while (cursor);
  return ids;
}

test('every match at once equals the walk over all pages, in the same order', () => {
  for (const [search, qs] of [[many.search, ''], [many.search, 'state=Alpha'], [many.search, 'state=Beta&district=D0'],
    [archive, ''], [archive, 'state=Bihar'], [archive, 'q=road'], [archive, 'sort=deadline']] as const) {
    const all = search(parseQuery(new URLSearchParams(qs)), true);
    assert.deepEqual(all.items.map(t => t.id + '/' + t.matchedLotId), walk(search, qs), qs);
    assert.equal(all.total, all.items.length, qs);
    assert.equal(all.next, null, qs);
  }
  assert.ok(walk(many.search, '').length > 12, 'the synthetic catalogue spans several pages');
});

test('every match at once takes no cursor', () => {
  const first = many.search(parseQuery(new URLSearchParams()));
  assert.throws(() => many.search({ ...parseQuery(new URLSearchParams()), cursor: first.next! }, true), /Page outside/);
});

test('a download and the manifest counts each run one search', () => {
  let calls = 0;
  const counted = (q: ReturnType<typeof parseQuery>, all?: boolean) => (calls++, many.search(q, all));
  const { rows } = rowsFor(counted, parseQuery(new URLSearchParams()));
  assert.equal(calls, 1);
  assert.equal(rows.length, 61 * nit.lots.length);
  calls = 0;
  const counts = manifestCounts(counted);
  assert.equal(counts.tenders, 61);
  assert.equal(counts.lots, 61 * nit.lots.length);
  assert.equal(calls, 1 + (1 + 2), 'one search for the counts; the state list asks once plus once per state (2)');
});
