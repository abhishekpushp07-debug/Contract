import test from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Tender } from '../lib/catalogue.ts';
import { completeness } from '../lib/completeness.ts';
import { current, liveEditions, newMemo, openLots, parseQuery, publish, type Catalogue } from '../lib/search.ts';
import { syntheticRecords } from './support/synthetic-edition.mts';

// L11.11: a deadline that passes rebuilds the catalogue from the edition's memo. It must serve exactly what a fresh publish of
// the same open records serves.
const at = (deadline: string) => Date.parse(deadline + ':00+05:30');
const asOf = '2026-12-16';
const closing = (records: Tender[]) => records.flatMap(t => t.lots.map(l => at(l.deadline!))).sort((a, b) => a - b);

// Real sample records (with traces and evidence) given spread deadlines, plus a synthetic edition.
const sample: Tender[] = (JSON.parse(readFileSync('data/sample.json', 'utf8')) as Tender[]).filter(t => t.lots.every(l => !l.status))
  .map((t, i) => ({ ...t, lots: t.lots.map((lot, k) => ({ ...lot, timeZone: 'IST' as const,
    deadline: '2026-12-16T' + String(9 + ((i + k) % 8)).padStart(2, '0') + ':' + ((i * 7 + k * 15) % 60 > 30 ? '30' : '00') })) }));
const big = syntheticRecords(400, 3);

const queries = ['', 'q=boundary+wall', 'q=drain+nali', 'q=patna', 'q=road&sort=deadline', 'sort=newest', 'sort=value', 'q=NIT-5',
  'state=Bihar', 'state=Bihar&district=Patna', 'state=Odisha&amended=1', 'category=Works', 'q=madrasa', 'q=museum', 'q=zzzz'];

function same(memoised: Catalogue, fresh: Catalogue, label: string) {
  assert.equal(memoised.revision, fresh.revision, label + ' revision');
  assert.deepEqual(memoised.coverage, fresh.coverage, label + ' coverage');
  assert.deepEqual(memoised.statePaths, fresh.statePaths, label + ' statePaths');
  for (const qs of queries) {
    const query = parseQuery(new URLSearchParams(qs));
    const a = memoised.search(query), b = fresh.search(query);
    assert.deepEqual(a, b, label + ' ' + qs);
    assert.deepEqual(memoised.search(query, true), fresh.search(query, true), label + ' all ' + qs);
    if (a.next) assert.deepEqual(memoised.search({ ...query, cursor: a.next }), fresh.search({ ...query, cursor: a.next }), label + ' page 2 ' + qs);
  }
  const first = fresh.search({}, true).items.slice(0, 5).map(t => t.id);
  assert.deepEqual(memoised.search({ ids: first }), fresh.search({ ids: first }), label + ' ids');
  for (const q of [{}, { q: 'works' }, { scope: 'national' as const }, { state: 'Bihar' }, { state: 'Bihar', scope: 'national' as const }]) {
    assert.deepEqual(memoised.searchBuyers(q), fresh.searchBuyers(q), label + ' buyers ' + JSON.stringify(q));
  }
  assert.deepEqual(completeness(memoised.search), completeness(fresh.search), label + ' completeness');
}

for (const [name, records] of [['sample', sample], ['synthetic', big]] as const) {
  test('a memoised rebuild after each passing deadline equals a fresh publish (' + name + ')', () => {
    const times = closing(records);
    const memo = newMemo();
    const full = publish(records, asOf, 'live', false, memo);
    same(full, publish(records, asOf, 'live'), 'full');
    // Forward over several deadline steps, then back again (a clock that moves back sees more lots), then past the last.
    const steps = [0.1, 0.4, 0.7, 0.95, 0.4, 0.1].map(f => times[Math.floor(times.length * f)]).concat(times.at(-1)! + 1);
    let previous: Catalogue = full;
    for (const time of steps) {
      const rows = openLots(records, time);
      const memoised = publish(rows, asOf, 'live', false, memo);
      same(memoised, publish(openLots(records, time), asOf, 'live'), name + ' @' + time);
      // Each rebuilt catalogue has its own search function, so a memoised answer never serves an older one.
      assert.notEqual(memoised.search, previous.search);
      previous = memoised;
      // A closed and an open lot: findTender answers the same tenders, with only the open lots.
      const open = new Set(rows.map(t => t.id));
      for (const t of records) {
        const found = memoised.findTender(t.id);
        assert.equal(!!found, open.has(t.id));
        if (found) assert.deepEqual(found.lots.map(l => l.id), rows.find(r => r.id === t.id)!.lots.map(l => l.id));
      }
    }
    assert.ok(records.some(t => !openLots(records, times.at(-1)! + 1).some(r => r.id === t.id)), 'a closed tender exists');
    // The edition's records were not changed by serving it.
    assert.deepEqual(records, name === 'sample' ? sample : big);
  });
}

test('completeness follows each rebuilt catalogue, not the first one served', () => {
  const times = closing(sample), memo = newMemo();
  const first = publish(openLots(sample, times[0] - 1), asOf, 'live', false, memo);
  const later = publish(openLots(sample, times.at(-2)!), asOf, 'live', false, memo);
  assert.ok(completeness(first.search).totals.lots > completeness(later.search).totals.lots);
});

test('a new edition with the same ids never reuses another edition\'s memo', () => {
  const memo = newMemo();
  publish(big, asOf, 'live', false, memo);
  // The next edition is a new set of objects. Even handed the old memo it serves its own titles.
  const next: Tender[] = JSON.parse(JSON.stringify(big)).map((t: Tender) => ({ ...t, title: t.title + ' Quillwort', buyer: t.buyer + ' Two' }));
  same(publish(next, asOf, 'live', false, memo), publish(next, asOf, 'live'), 'edition 2');
  assert.equal(publish(next, asOf, 'live', false, memo).search(parseQuery(new URLSearchParams('q=quillwort'))).total, next.length);
  assert.equal(publish(big, asOf, 'live', false, memo).search(parseQuery(new URLSearchParams('q=quillwort'))).total, 0);
});

test('records that no longer validate are refused, memo or not', () => {
  const memo = newMemo();
  publish(big, asOf, 'live', false, memo);
  const bad = openLots(big, 0).map((t, i) => i ? t : { ...t, lots: t.lots.map(l => ({ ...l, estimate: -1 })) });
  assert.throws(() => publish(bad, asOf, 'live', false, memo), /Invalid lot/);
  assert.throws(() => publish(bad, asOf, 'live'), /Invalid lot/);
});

test('current() serves the same catalogue as a fresh publish at each passing deadline', t => {
  const root = mkdtempSync(join(tmpdir(), 'contract-memo-'));
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const dir = join(root, 'editions');
  mkdirSync(dir);
  const body = JSON.stringify(big);
  writeFileSync(join(dir, 'e1.json'), body);
  writeFileSync(join(dir, 'current.json'), JSON.stringify({ edition: createHash('sha256').update(body).digest('hex'), file: 'e1.json',
    generated_at: '2026-12-16T03:00:00Z', count: big.length }));
  const times = closing(big);
  let now = times[0] - 3_600_000;
  const archive = { ...current(), edition: { digest: 'x', source: 'archive' as const, refreshFailed: false } };
  const serve = liveEditions(dir, archive, () => now);
  assert.equal(serve().edition?.source, 'live');
  for (const f of [0.2, 0.5, 0.8, 0.5]) {
    now = times[Math.floor(times.length * f)] + 1000;
    const served = serve();
    assert.equal(served.edition?.source, 'live');
    const fresh = publish(openLots(big, now), '2026-12-16', 'live');
    assert.equal(served.revision, fresh.revision);
    assert.deepEqual(served.search({}, true), fresh.search({}, true));
    assert.deepEqual(served.search(parseQuery(new URLSearchParams('q=boundary wall'))), fresh.search(parseQuery(new URLSearchParams('q=boundary wall'))));
    assert.deepEqual(served.coverage, fresh.coverage);
    assert.equal(serve(), served, 'the same view is served until another deadline passes');
  }
});
