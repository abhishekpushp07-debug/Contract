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

test('district choices use the entire archive, limited only by the selected state', () => {
  const first = Array.from({length: 12}, (_, i) => ({...nit, id:'first-' + i, lots:[nit.lots[0]]}));
  const catalogue = makeCatalogue([...first, nit, findTender('karaikal-roads-26')!, findTender('iitk-boundary-38')!], '2026-12-12');
  const bihar = ['Darbhanga', 'Saharsa'].map(district => ({state:'Bihar', district}));
  const karaikal = {state:'Puducherry', district:'Karaikal'};
  assert.deepEqual(catalogue.search({}).districts, [bihar[0], karaikal, bihar[1]]);
  assert.deepEqual(catalogue.search({state:'Bihar', ids:[], district:'Saharsa', amended:true, q:'x'}).districts, bihar);
  assert.deepEqual(catalogue.search({state:'Puducherry'}).districts, [karaikal]);
  assert.deepEqual(catalogue.search({state:'Uttar Pradesh'}).districts, []);
  assert.equal(catalogue.search({state:'Uttar Pradesh'}).total, 1);
});

test('saved IDs, reference, work, district, amendment and sort all constrain the same matched lot', () => {
  const pair = {state:'Bihar', district:'Saharsa', ids:[nit.id]};
  const params = new URLSearchParams('state=Bihar&district=+सहरसा+&ids=' + nit.id + '&amended=1');
  const result = search(parseQuery(params));
  assert.equal(result.total, 1);
  assert.equal(result.items[0].matchedLotId, '02');
  assert.equal(result.items[0].lots.length, 2);
  assert.equal(search({...pair, q:nit.reference, sort:'deadline'}).items[0].matchedLotId, '02');
  assert.equal(search({...pair, q:'madrasa'}).total, 0);
  assert.equal(search({...pair, district:'Darbhanga', amended:true}).total, 0);
  assert.equal(search({...pair, district:'Darbhanga', sort:'value'}).items[0].matchedLotId, '01');
  assert.equal(search({...pair, ids:[]}).total, 0);
  assert.equal(search({...pair, state:'Puducherry'}).total, 0);
  assert.equal(search({...pair, district:'Sahar'}).total, 0);
  assert.equal(search({...pair, district:'Unknown'}).total, 0);
});

test('buyer, venue, city, text, arbitrary keywords and district without state create no district matches', () => {
  const venue = {...nit.lots[0], district:undefined, city:'Patna', title:'Meeting in Patna', aliases:['Patna'],
    evidence:[{label:'Opening venue', note:'Patna', url:nit.source}]};
  const incomplete = {...nit.lots[1], state:undefined};
  const index = makeCatalogue([{...nit, buyer:'Patna office', lots:[venue, incomplete]}], '2026-12-12');
  assert.equal(index.search({q:'Patna'}).total, 1);
  assert.deepEqual(index.search({}).districts, []);
  for (const district of ['Patna', 'Saharsa', 'सहरसा', 'Darbhanga']) {
    assert.equal(index.search({district}).total, 0);
  }
  assert.equal(search({district:'museum',ids:[nit.id]}).total, 0);
});

test('district spellings resolve in either direction while preserving the printed lot', () => {
  for (const district of ['दरभंगा', 'darbhangā', 'DARBHANGA']) {
    assert.equal(search({district, ids:[nit.id]}).items[0].matchedLotId, '01');
  }
  const original = {...nit.lots[0], district:'Purnea'};
  const index = makeCatalogue([{...nit, lots:[original]}], '2026-12-12');
  assert.deepEqual(index.search({}).districts, [{state:'Bihar', district:'Purnia'}]);
  for (const district of ['Purnia', 'Purnea', 'पूर्णिया', 'पूर्णियाँ']) {
    assert.equal(index.search({district}).items[0].lots[0].district, 'Purnea');
  }
  assert.equal(index.search({district:'पूर्णिय'}).total, 0);
});

test('a multi-site notice matches any explicitly named work district once, without borrowing from another lot', () => {
  const sites = {...nit.lots[0], district:undefined, workDistricts:['Araria', 'Siwan', 'Madhubani']};
  const index = makeCatalogue([{...nit, lots:[sites, nit.lots[1]]}], '2026-12-12');
  assert.deepEqual(index.search({}).districts.map(p => p.district), ['Araria','Madhubani','Saharsa','Siwan']);
  for (const district of ['Araria', 'Siwan', 'सीवान', 'Madhubani']) {
    const results = index.search({district});
    assert.equal(results.total, 1);
    assert.equal(results.items[0].matchedLotId, '01');
    assert.equal(index.search({district, amended:true}).total, 0);
  }
  assert.equal(index.search({district:'Darbhanga'}).total, 0);
  for (const extra of [{district:'Patna'}, {state:undefined}, {workDistricts:[]}, {workDistricts:[' ']},
    {workDistricts:['Siwan','siwan']}]) {
    assert.throws(() => makeCatalogue([{...nit, lots:[{...sites, ...extra}]}], '2026-12-12'), /Invalid lot/);
  }
});

test('a shared district name requires a state even when saved IDs would hide the collision', () => {
  const places = ['Chhattisgarh', 'Himachal Pradesh'];
  const index = makeCatalogue(places.map((state, i) => ({
    ...nit, id:'row-' + i, lots:[{...nit.lots[0], state, district:'Bilaspur'}],
  })), '2026-12-12');
  const district = 'Bilaspur';
  assert.deepEqual(index.search({}).districts, places.map(state => ({state, district})));
  assert.throws(() => index.search({district, ids:['row-0']}), QueryError);
  assert.equal(index.search({district, state:places[1]}).items[0].id, 'row-1');
  assert.equal(index.search({district, state:'Bihar'}).total, 0);
});

test('district parameter validation and cursors never silently broaden a query', () => {
  for (const qs of ['district=a&district=b','district=x%00y','district=' + 'x'.repeat(101)]) {
    assert.throws(() => parseQuery(new URLSearchParams(qs)), QueryError);
  }
  const index = makeCatalogue(Array.from({length:13}, (_, i) => ({...nit, id:'trial-' + i})), '2026-12-12');
  const district = 'Saharsa';
  const cursor = index.search({district}).next!;
  assert.ok(cursor);
  assert.equal(index.search({district, cursor}).items[0].matchedLotId,'02');
  assert.throws(() => index.search({district:'Darbhanga', cursor}), QueryError);
  assert.throws(() => index.search({cursor}), QueryError);
});
