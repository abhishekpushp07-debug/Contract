import test from 'node:test';
import assert from 'node:assert/strict';
import { parseQuery, makeCatalogue, search, findTender, QueryError, coverage } from '../lib/search.ts';
import { reply } from '../lib/response.ts';

const nit = findTender('bsbccl-nit04-2026')!;
const get = (q: string) => search({q}).items.find(t => t.id === nit.id);
test('issuer reference across punctuation and both scripts', () => {
  for (const q of ['NIT-04/2026-27', 'nit04 2026/27', 'NIT ०४/२०२६ २७']) {
    assert.equal(search({q}).items[0].id, nit.id);
  }
});
test('worksite, filter and activity must match within one lot', () => {
  assert.equal(get('सहरसा संग्रहालय')?.matchedLotId, '02');
  assert.equal(get('museum Saharsa')?.matchedLotId, '02');
  assert.equal(get('Darbhanga madrasa')?.matchedLotId, '01');
  assert.equal(get('दरभंगा संग्रहालय'), undefined);
  assert.equal(get('Darbhanga museum'), undefined);
  assert.equal(get('Saharsa madrasa'), undefined);
  assert.equal(search({q:'Darbhanga madrasa', amended:true, ids:[nit.id]}).total, 0);
  assert.equal(search({q:'Saharsa', amended:true, ids:[nit.id]}).total, 1);
  assert.equal(nit.matchedLotId, undefined);
});
test('two extensions never override the neighbouring lot', () => {
  const [a,b] = nit.lots;
  assert.equal(a.deadline, '2026-06-10T15:00');
  assert.equal(a.emd, 464000);
  assert.equal(b.emd, 2361700);
  assert.equal(b.deadline, '2026-06-22T15:00');
  assert.deepEqual(b.changes.map(c => c.to), ['2026-06-15T15:00', '2026-06-22T15:00']);
  assert.equal(a.changes.length, 0);
  assert.equal(new Set(b.changes.map(c => c.evidence.url)).size, 2);
});
test('withdrawal cannot retain an actionable deadline', () => {
  const lot = findTender('bsbccl-nit82-2025')!.lots[0];
  assert.equal(lot.status, 'withdrawn');
  assert.equal(lot.deadline, undefined);
});
test('empty saved list and bad parameters fail closed', () => {
  assert.equal(search(parseQuery(new URLSearchParams('ids='))).total, 0);
  for (const qs of ['q=x&q=y','ids=one,bad%20key','sort=flag','amended=ok','q='+'x'.repeat(161),'not=a']) {
    assert.throws(() => parseQuery(new URLSearchParams(qs)), QueryError);
  }
  assert.equal(search({q:'***'}).total, 0);
  assert.equal(findTender('unknown'), undefined);
});
test('stable pagination and cursor is bound to the query and edition', () => {
  const first = search({});
  assert.ok(first.next);
  const second = search({cursor:first.next});
  assert.equal(second.items.some(b => first.items.some(a => a.id === b.id)), false);
  assert.throws(()=>search({cursor:first.next!,state:'Bihar'}), QueryError);
  const copy = makeCatalogue([nit], '2026-01-01');
  assert.throws(()=>copy.search({cursor:first.next!}), QueryError);
});
test('repeated IDs or unsafe evidence are rejected before publication', () => {
  assert.throws(() => makeCatalogue([nit,nit], '2026-01-01'));
  assert.throws(() => makeCatalogue([{...nit,source:'javascript:void(0)'}], '2026-01-01'));
  assert.throws(() => makeCatalogue([{...nit,lots:[nit.lots[0],nit.lots[0]]}], '2026-01-01'));
});
test('unknown values sort last and do not become zero', () => {
  const modified = {...nit, id:'new', lots:[{...nit.lots[0], deadline:undefined, estimate:undefined}]};
  const archive = makeCatalogue([modified,nit], '2026-01-01');
  assert.equal(archive.search({sort:'deadline'}).items[1].id, 'new');
  assert.equal(archive.search({sort:'value'}).items[0].matchedLotId, '02');
  assert.equal(archive.search({sort:'value'}).items[1].lots[0].estimate, undefined);
});
test('private responses are never cached and public revalidation respects ETags', () => {
  const req = new Request('https://example.invalid/api/v1/tenders');
  const result = reply(req,nit);
  assert.equal(reply(req,nit,true).headers.get('Cache-Control'), 'private, no-store');
  const recheck = new Request(req, {headers: {'If-None-Match':result.headers.get('etag')!}});
  assert.equal(reply(recheck,nit).status, 304);
  assert.equal(reply(recheck,{...nit,title:'changed'}).status, 200);
});
test('national scope remains distinct from measured coverage', () => {
  assert.equal(new Set(coverage.jurisdictions.map(j => j.name)).size, 36);
  assert.equal(coverage.jurisdictions.filter(j => j.kind === 'state').length, 28);
  assert.equal(coverage.nationalRecall, null);
  assert.ok(coverage.jurisdictions.every(j => j.liveCoverage === 'unverified'));
});

test('an exact full ID excludes rows with coincidental number tokens', () => {
  const incidental = {...nit, id:'other', reference:'NIT-01/2026-27', title:'04 workshops'};
  const otherBuyer = {...nit, id:'same-ref', buyer:'Other buyer'};
  const index = makeCatalogue([incidental, nit, otherBuyer],'2026-12-11');
  assert.deepEqual(index.search({q:'NIT 04 2026 27'}).items.map(t=>t.id),[nit.id,'same-ref']);
});

test('bilingual and spacing variants preserve the original text', () => {
  const a = {...nit, title:'Pant Bhawan interior 7th floor', id:'bldg'};
  const b = {...nit, title:'Security works in Nalanda', id:'security'};
  const c = {...nit, title:'Boy s hostel at Nawada and Buxar', id:'hostel'};
  const index = makeCatalogue([a,b,c],'2026-12-11');
  for (const [q,expected] of [
    ['Pant Bhavan interior seventh floor',a], ['नालंदा सुरक्षा',b], ['Nawada Buxar boys hostel',c],
  ] as const) {
    assert.equal(index.search({q}).items[0].title,expected.title);
  }
});

test('same score has repeatable result order across imports', () => {
  const other = {...nit, id:'different'};
  const ids = (catalogue: ReturnType<typeof makeCatalogue>) =>
    catalogue.search({q:'Bihar'}).items.map(v=>v.id);
  assert.deepEqual(ids(makeCatalogue([other, nit],'2026-12-11')),ids(makeCatalogue([nit,other],'2026-12-11')));
});
