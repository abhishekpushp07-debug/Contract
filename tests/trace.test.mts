import { test } from 'node:test';
import assert from 'node:assert/strict';
import records from '../data/sample.json' with {type: 'json'};
import type { Tender } from '../lib/catalogue.ts';
import { sourceTraceFor } from '../lib/source-trace.ts';
import { findTender, makeCatalogue, search } from '../lib/search.ts';

const example = records.find(r => r.id === 'bsbccl-nit04-2026') as Tender;

test('archived bidding citations stay off list payloads and are keyed to the actual lot', () => {
  const ready = (records as Tender[]).filter(r => sourceTraceFor(r));
  assert.equal(ready.length, 3);
  for (const row of ready) {
    const detail = findTender(row.id)!;
    const hit = search({ids:[row.id]}).items[0];
    assert.equal(detail.hasSourceTrace, true);
    assert.equal(hit.hasSourceTrace, true);
    assert.ok(!('instructionsUrl' in hit));
    assert.equal(sourceTraceFor(detail)?.reference, row.reference);
  }
  const trace = sourceTraceFor(example)!;
  assert.equal(trace.destination, 'Bihar eProc2');
  assert.deepEqual(trace.changes.map(c => [c.lot,c.to]), [['02','2026-06-15T15:00'],['02','2026-06-22T15:00']]);
  assert.notEqual(trace.amendmentUrl, trace.noticeUrl);
});

test('a stale citation cannot follow an ID to another notice or move between lots', () => {
  for (const patch of [
    { reference: 'Different' }, { source: 'https://issuer.example/' }, {issued: '2020-02-01'},
    { lots: [example.lots[0]] }, { lots: [{...example.lots[0], evidence:[]}, example.lots[1]] },
    { lots: [{...example.lots[0], changes:example.lots[1].changes}, {...example.lots[1], changes:[]}] }
  ]) assert.equal(sourceTraceFor({...example, ...patch}), undefined);
  const altered = structuredClone(example);
  altered.lots[1].changes[0].evidence.url = 'https://issuer.example/correction.pdf';
  assert.equal(sourceTraceFor(altered), undefined);
  const replay = makeCatalogue([{ ...altered, hasSourceTrace:true }], '2026-12-11');
  assert.equal(replay.findTender(altered.id)?.hasSourceTrace, undefined);
});
