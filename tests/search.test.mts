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

test('an absent fiscal reference cannot match a transposed serial or incidental title digits', () => {
  const incidental = {...nit, id:'civil', reference:'49/Civil/D3/2026-27', title:'NIT for 40 classrooms'};
  const requested = {...nit, id:'nit40', reference:'NIT-40/2026-27'};
  const absent = makeCatalogue([nit, incidental], '2026-12-12');
  const present = makeCatalogue([nit, incidental, requested], '2026-12-12');
  const first = absent.search({state:'Bihar'});
  for (const q of ['NIT-40/2026-27', 'NIT ४० २०२६ २७', 'Nit40202627']) {
    assert.equal(absent.search({q}).total, 0, q);
    assert.deepEqual(present.search({q}).items.map(t => t.id), [requested.id], q);
    const result = absent.search({q, state:'Bihar', buyer:nit.buyer});
    assert.deepEqual(result.districts, first.districts);
    assert.deepEqual(result.items, []);
    assert.equal(result.next, null);
    assert.throws(() => absent.search({q, cursor:'bad'}), QueryError);
  }
  for (const q of [
    'NIT-80/2025-26', 'N.I.T. ८०/२०२५–२६', 'nit80202526', 'E-NIT 080 2025 26',
    'Rfp-1/2025-26', 'EOI ००७ २०२५ २६', 'RFQ 105/2025-2026', 'NIQ032025/26',
  ]) {
    const decoy = {...nit, id:'incidental', reference:'NIT-08/2025-26', title:'See ' + q};
    const index = makeCatalogue([decoy], '2026-12-12');
    assert.equal(index.search({q}).total, 0, q);
  }
});

test('different serials can share compact digits without sharing a fiscal reference', () => {
  const a = {...nit, id:'a', reference:'NIT-17/2020-2021'};
  const b = {...nit, id:'b', reference:'NIT-1720/2020-21', buyer:'Other buyer'};
  const copy = {...a, id:'copy', reference:'N.I.T. १७ २०२० २०२१', buyer:'Third buyer'};
  const joined = {...a, id:'joined', reference:'NIT1720202021'};
  const both = makeCatalogue([a, b, copy], '2026-12-12');
  const long = makeCatalogue([a, copy], '2026-12-12');
  const short = makeCatalogue([b], '2026-12-12');
  for (const q of [a.reference, copy.reference, 'Nit17/20202021', 'NIT 172020-2021']) {
    assert.deepEqual(both.search({q}).items.map(t => t.id), [a.id, copy.id], q);
    assert.equal(short.search({q}).total, 0, q);
    assert.equal(both.search({q, buyer:b.buyer}).total, 0, q);
  }
  for (const q of [b.reference, 'NIT १७२० २०२० २१', 'nit1720/202021', 'NIT 17202020-21']) {
    assert.deepEqual(both.search({q}).items.map(t => t.id), [b.id], q);
    assert.equal(long.search({q}).total, 0, q);
  }
  for (const q of [joined.reference, 'NIT १७२०२०२०२१']) {
    assert.equal(both.search({q}).total, 0);
    assert.equal(both.search({q, ids:[b.id], buyer:b.buyer}).total, 0);
    assert.deepEqual(long.search({q}).items.map(t => t.id), [a.id, copy.id]);
    assert.deepEqual(short.search({q}).items.map(t => t.id), [b.id]);
  }
  const compactOnly = makeCatalogue([joined], '2026-12-12');
  assert.equal(compactOnly.search({q:joined.reference}).total, 1);
  assert.equal(compactOnly.search({q:a.reference}).total, 1);
});

test('a differently grouped year cannot borrow digits from the serial', () => {
  const other = {...nit, id:'variant', reference:'NIT-0420/26-27'};
  const both = makeCatalogue([nit, other], '2026-12-12');
  for (const [target, wrong] of [[nit, other], [other, nit]]) {
    const q = target.reference;
    assert.equal(makeCatalogue([wrong], '2026-12-12').search({q}).total, 0);
    assert.deepEqual(both.search({q}).items.map(t => t.id), [target.id]);
  }
  assert.equal(both.search({q:'nit04202627'}).total, 0);
  const civil = {...nit, id:'civil', reference:'38/Civil/D3/2026-27'};
  assert.equal(makeCatalogue([civil], '2026-12-12').search({q:'38civilD3202627'}).total, 1);
});

test('a compact key collision cannot turn a partial reference into an exact lookup', () => {
  const target = {...nit, id:'target', reference:'NIT-120/2021-22'};
  const collision = {...nit, id:'other', reference:'NIT-1/2020-21', title:'120 classrooms in 2021'};
  const literal = {...nit, id:'literal', reference:'NIT-120/2021'};
  const alone = makeCatalogue([target], '2026-12-12');
  const together = makeCatalogue([target, collision], '2026-12-12');
  const complete = makeCatalogue([target, collision, literal], '2026-12-12');
  for (const q of ['NIT 120/2021', 'Nit १२० २०२१']) {
    assert.deepEqual(alone.search({q}).items.map(t => t.id), [target.id]);
    assert.deepEqual(together.search({q}).items.map(t => t.id), [target.id]);
    assert.deepEqual(complete.search({q}).items.map(t => t.id), [literal.id]);
  }
});

test('complete references keep leading zeros, distinct buyers and lot filters', () => {
  const a = {...nit, id:'first', reference:'EOI-007/2025-26'};
  const b = {...a, id:'second', buyer:'Second buyer', reference:'Eoi ००७ २०२५ २६'};
  const other = {...a, id:'other', reference:'EOI-7/2025-26', title:'007 classrooms'};
  const index = makeCatalogue([other,b,a], '2026-12-12');
  for (const q of ['EOI-007/2025-26', 'E.O.I. ००७–२०२५/२६', 'eoi007202526']) {
    assert.deepEqual(index.search({q}).items.map(t => t.id), [a.id,b.id]);
    const result = index.search({q, buyer:b.buyer, amended:true, district:'Saharsa', sort:'value'});
    assert.deepEqual(result.items.map(t => [t.reference, t.matchedLotId]), [[b.reference, '02']]);
    assert.equal(index.search({q, ids:[other.id]}).total, 0);
  }
});

test('partial years, unrelated codes and mixed keyword searches still match text', () => {
  const row = {...nit, id:'school', reference:'NIT-08/2025-26',
    title:'School 80, NIT 120/2026, ABC 80/2025-26, RFP 40 20 26 27'};
  const index = makeCatalogue([row], '2026-12-12');
  for (const q of ['nit 80 2025 26 school', 'NIT 80', 'NIT-120/2026', 'ABC 80/2025-26', 'RFP 40 20 26 27']) {
    assert.equal(index.search({q}).total, 1, q);
  }
  assert.equal(index.search({q:'nit 80 2025 26'}).total, 0);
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

// L11.10: newest first.
const dated = (id: string, issued: string | undefined, checked?: string) =>
  ({ ...nit, id, reference: 'R-' + id, issued, checked, lots: [{ ...nit.lots[0], deadline: '2026-09-01T10:00' }] });
const rows = [dated('b', '2026-05-02', '2026-05-03T00:00:00Z'), dated('a', '2026-05-02', '2026-05-03T00:00:00Z'),
  dated('old', '2026-04-01'), dated('none', undefined), dated('fresh', '2026-05-02', '2026-05-04T00:00:00Z'), dated('new', '2026-06-01')];
const order = (c: ReturnType<typeof makeCatalogue>, q: Parameters<typeof c.search>[0]) => c.search(q, true).items.map(t => t.id);
test('newest: issued desc, then checked desc, then id; undated last', () => {
  const c = makeCatalogue(rows, '2026-12-12');
  assert.deepEqual(order(c, { sort: 'newest' }), ['new', 'fresh', 'a', 'b', 'old', 'none']);
  assert.equal(parseQuery(new URLSearchParams('sort=newest')).sort, 'newest');
  assert.throws(() => parseQuery(new URLSearchParams('sort=oldest')), QueryError);
});
test('live default without q is newest; with q relevance is unchanged; archive keeps position order', () => {
  const live = makeCatalogue(rows, '2026-12-12', 'live'), arch = makeCatalogue(rows, '2026-12-12');
  assert.deepEqual(order(live, {}), ['new', 'fresh', 'a', 'b', 'old', 'none']);
  assert.deepEqual(order(live, { sort: 'relevance' }), ['new', 'fresh', 'a', 'b', 'old', 'none']);
  assert.deepEqual(order(arch, {}), ['b', 'a', 'old', 'none', 'fresh', 'new']);
  assert.deepEqual(order(arch, { sort: 'relevance' }), ['b', 'a', 'old', 'none', 'fresh', 'new']);
  // Equal scores under a query: the existing rule (issue date, then id) still applies, not the checked time.
  const q = order(live, { q: nit.title.split(' ')[0] });
  assert.deepEqual(q.slice(0, 5), ['new', 'a', 'b', 'fresh', 'old']);
});
