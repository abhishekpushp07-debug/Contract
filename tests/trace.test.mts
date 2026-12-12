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

test('an extra lot or renamed unamended lot cannot inherit the same original PDF', () => {
  const [first, second] = example.lots;
  const other = {...first, id:'03'};
  for (const lots of [[first, second, other], [other, second], [first, {...second, id:first.id}]]) {
    assert.equal(sourceTraceFor({...example, lots}), undefined);
  }
  assert.ok(sourceTraceFor({...example, lots:[second, first]}));
});

test('the unamended cutoff and the final revised deadline must both agree', () => {
  for (const index of [0, 1]) {
    const altered = structuredClone(example);
    altered.lots[index].deadline = '2026-06-19T15:00';
    assert.equal(sourceTraceFor(altered), undefined);
    const catalog = makeCatalogue([{...altered, hasSourceTrace:true}], '2026-12-11');
    assert.equal(catalog.findTender(altered.id)?.hasSourceTrace, undefined);
    delete altered.lots[index].deadline;
    assert.equal(sourceTraceFor(altered), undefined);
  }
});

test('broken or reversed amendments and withdrawals invalidate the full trace', () => {
  const broken = structuredClone(example);
  broken.lots[1].changes[1].from = '2026-06-10T15:00';
  assert.equal(sourceTraceFor(broken), undefined);
  const reversed = structuredClone(example);
  reversed.lots[1].changes.reverse();
  assert.equal(sourceTraceFor(reversed), undefined);
  for (const status of ['cancelled', 'withdrawn'] as const) {
    const inactive = structuredClone(example);
    inactive.lots[0].status = status;
    assert.equal(sourceTraceFor(inactive), undefined);
  }
});

test('each lot must retain the reviewed original page as its first citation', () => {
  for (const anchor of ['', '#page=2', '#page=10']) {
    const altered = structuredClone(example);
    const original = altered.lots[0].evidence[0];
    altered.lots[0].evidence.unshift({...original, url:original.url.split('#')[0] + anchor});
    assert.equal(sourceTraceFor(altered), undefined);
  }
});
