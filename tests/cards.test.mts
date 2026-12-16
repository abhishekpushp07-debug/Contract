import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import sample from '../data/sample.json' with { type: 'json' };
import type { Tender } from '../lib/catalogue.ts';
import { checkedAt, checkWarning, correction, documents, issuerTime, lotPath, sourceFor, worksitePath } from '../lib/cards.ts';
import { makeCatalogue, parseQuery, QueryError, search, statePaths } from '../lib/search.ts';

const publicCatalogue = makeCatalogue(sample as Tender[], '2026-12-11');
const nit = publicCatalogue.findTender('bsbccl-nit04-2026')!;
const [first, second] = nit.lots;

test('Use real observation instants in IST and preserve both edges of the issuer day', () => {
  assert.equal(checkedAt('2026-11-29T18:29:59.999999Z'), '29 Nov 2026, 23:59 IST');
  assert.equal(checkedAt('2026-11-29T18:30:00Z'), '30 Nov 2026, 00:00 IST');
  assert.equal(checkedAt('2026-11-30T00:00:00+05:30'), '30 Nov 2026, 00:00 IST');
  for (const instant of [undefined, '2026-11-30', '2026-11-30T14:20:00', '2026-11-31T15:00:00Z']) {
    assert.equal(checkedAt(instant), undefined);
  }
  assert.equal(issuerTime('2026-11-30'), '30 Nov 2026');
  assert.equal(issuerTime('2026-11-30T00:01+05:30'), '30 Nov 2026 · 00:01 IST');
  assert.equal(issuerTime('2026-11-30T23:59-05:00'), '30 Nov 2026 · 23:59 UTC-05:00');
  assert.equal(issuerTime('2026-11-30T11:00'), '30 Nov 2026 · 11:00 issuer local');
});

test('A failed register listing must bind to this observation', () => {
  const item = publicCatalogue.findTender('dumka-classrooms-10')!;
  assert.equal(item.refreshFailed, true);
  assert.equal(checkWarning(item), 'Refresh failed · Last known record');
  for (const patch of [{ id: 'other' }, { reference: 'other' }, { buyer: 'other' },
    { source: 'https://different.example/' }, { checked: '2026-11-30T15:00Z' }]) {
    const copy = { ...item, ...patch };
    assert.equal(makeCatalogue([copy], '2026-12-11').findTender(copy.id)?.refreshFailed, undefined);
  }
});

test('Use the matched source and latest consistent correction, independent of the title', () => {
  assert.equal(correction(first), undefined);
  assert.equal(correction(second), second.changes[1].evidence);
  assert.equal(correction({ ...second, deadline: second.changes[0].to }), null);
  assert.equal(correction({ ...second, status: 'cancelled', deadline: undefined }), undefined);
  assert.equal(sourceFor(nit, second), second.evidence[0]);
  const revised = { ...nit, title: 'Updated title' };
  assert.equal(lotPath(nit.id, 'B/04'), lotPath(revised.id, 'B/04'));
  assert.equal(lotPath(nit.id, 'B/04'), '/?tender=bsbccl-nit04-2026&lot=B%2F04');
  assert.equal(documents(second), '3 source-only');
  assert.equal(documents({ ...first, evidence: [] }), 'No file attached');
  // L11.13: documents named on the portal, with no link to any of them.
  const listed = 'Documents published with this tender on the portal: NIT (nit.pdf, PDF, 120 KB). Download them from the tender\'s page on the portal.';
  assert.equal(documents({ ...first, evidence: [], notes: [...first.notes, listed] }), 'Documents listed on the portal');
  assert.equal(documents({ ...first, evidence: [], notes: [...first.notes, 'See ' + listed] }), 'No file attached');
  assert.equal(documents({ ...second, notes: [...second.notes, listed] }), '3 source-only');
  const files = [0,1,2].map(i => ({ label: String(i), url: 'https://board.example/' + i, access:'mirrored' as const }));
  assert.equal(documents({ ...first, evidence: [...files, ...first.evidence, ...files] }), '3 mirrored · 1 source-only');
});

test('Location links require supported names and city search stays inside one state and lot', () => {
  assert.equal(worksitePath(statePaths, {state:'Bihar'}), '/worksites/in-br');
  assert.equal(worksitePath(statePaths, {state:'Bihar', district:'Darbhanga'}), '/worksites/in-br/district/Darbhanga');
  assert.equal(worksitePath(statePaths, {state:'Karnataka', city:'Bengaluru'}), '/worksites/in-ka/city/Bengaluru');
  assert.equal(worksitePath(statePaths, {state:'Bihar', city:'../other'}), undefined);
  assert.throws(() => parseQuery(new URLSearchParams('city=Patna')), QueryError);
  const local = makeCatalogue(Array.from({length:13}, (_, id) => ({
    ...nit, id: 'n' + id, lots: [{...first, city:'Foo'}, {...second, city:'Bar'}],
  })), '2026-12-11');
  assert.equal(local.search({state:'Bihar', city:'Foo', district:'Saharsa'}).total, 0);
  const page = local.search({state:'Bihar', city:'Bar', district:'Saharsa'});
  assert.equal(page.items[0].matchedLotId, second.id);
  assert.throws(() => local.search({state:'Bihar', district:'Saharsa', cursor: page.next!}), QueryError);
});

// Derive membership from the raw lots, independently of the search index.
// Keep diagnostic messages free of private place names, identifiers and counts.
function checkCityScope(records: Tender[], lookup: typeof search) {
  const places = new Map<string, Set<string>>([
    ['Bihar', new Set(['Patna', 'Darbhanga', 'patna', 'Bengaluru'])],
    ['Karnataka', new Set(['Bengaluru', 'Patna'])],
  ]);
  for (const record of records) {
    for (const { state, city } of record.lots) {
      if (!state || !city) continue;
      if (!places.has(state)) places.set(state, new Set());
      places.get(state)!.add(city);
    }
  }
  for (const [state, cities] of places) {
    for (const city of cities) {
      const expected = new Map<string, Set<string>>();
      for (const record of records) {
        const lots = record.lots.filter(lot => lot.state === state && lot.city === city);
        if (lots.length) expected.set(record.id, new Set(lots.map(lot => lot.id)));
      }
      const seen = new Set<string>();
      let cursor: string | undefined;
      do {
        const page = lookup({ state, city, cursor });
        assert.ok(page.total === expected.size, 'Wrong city result total');
        assert.ok(!page.next || page.items.length, 'Empty intermediate page');
        for (const { id, matchedLotId } of page.items) {
          assert.ok(!seen.has(id), 'Duplicate tender across city results');
          assert.ok(matchedLotId && expected.get(id)?.has(matchedLotId), 'Unexpected tender or matching lot');
          seen.add(id);
        }
        cursor = page.next ?? undefined;
      } while (cursor);
      assert.ok(seen.size === expected.size, 'Missing city results');
    }
  }
}

test('Exact city and state select the evidenced lots throughout the public sample', () => {
  checkCityScope(sample as Tender[], publicCatalogue.search);
});

test('Exact city and state select the evidenced lots throughout the active archive', () => {
  const records = process.env.CONTRACT_ARCHIVE === 'local'
    ? JSON.parse(readFileSync('data/archive.local.json', 'utf8')) as Tender[]
    : sample as Tender[];
  checkCityScope(records, search);
});

test('Staleness requires a bound, exceeded age limit independently of a failed attempt', () => {
  const { buyer, source } = nit;
  const checked = '2026-11-12T12:04:00.123456+05:30';
  const item = { ...nit, checked };
  const failed = { ...item, refreshFailed: true };
  const policy = { buyer, source, checked, asOf: '2026-11-12T07:04:00.123456Z', maxAgeMinutes: 30 };
  const unknown = 'Refresh failed · Last known record';
  assert.equal(checkWarning(item), undefined);
  assert.equal(checkWarning(failed), unknown);
  assert.equal(checkWarning({ ...failed, checkPolicy: policy }), unknown);
  for (const patch of [{ source: 'other' }, { buyer: 'other' }, { checked: 'other' }, { maxAgeMinutes: 0 },
    { maxAgeMinutes: -1 }, { asOf: '2026-11-12T23:00:00' }, { asOf: '2026-11-12T06:50:00Z' }]) {
    assert.equal(checkWarning({ ...failed, checkPolicy: { ...policy, ...patch } }), unknown);
  }
  const checkPolicy = { ...policy, asOf: '2026-11-12T07:04:00.123457Z' };
  assert.equal(checkWarning({ ...failed, checkPolicy }), 'Refresh failed · Stale listing');
  assert.equal(checkWarning({ ...item, checkPolicy }), 'Stale listing');
});
