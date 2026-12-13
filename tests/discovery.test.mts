import test from 'node:test';
import { createHash } from 'node:crypto';
import assert from 'node:assert/strict';
import sample from '../data/sample.json' with {type: 'json'};
import { type Query, type Tender } from '../lib/catalogue.ts';
import { filterKeys } from '../lib/filters.ts';
import { makeCatalogue, parseQuery, parseBuyerQuery, QueryError } from '../lib/search.ts';

const { search, searchBuyers, revision } = makeCatalogue(sample as Tender[], '2026-12-11');
const nit = sample[0] as Tender;
const parse = (qs: string) => parseQuery(new URLSearchParams(qs));
const run = (qs: string) => search(parse(qs));
const scoped = (q: string) => searchBuyers(parseBuyerQuery(new URLSearchParams({ scope: 'national', q })));

test('National uses reviewed exact issuing names independently of the worksite', () => {
  const rows = run('scope=national');
  assert.equal(rows.total, 4);
  assert.ok(rows.items.every(t => t.buyer === 'Indian Institute of Technology Kanpur'));
  assert.equal(run('scope=national&state=Uttar+Pradesh').total, 4);
  assert.equal(run('scope=national&state=Bihar').total, 0);
  assert.equal(run('scope=national&state=Meghalaya').total, 0);
  const decoys = ['Central Road Branch', 'National Law School of India University', 'IIT Kanpur',
    'Indian Railways, State office', 'Indian Institute of Technology Kanpur East'].map((buyer, i) =>
    ({ ...nit, buyer, id: 'decoy' + i, title: 'CPWD Central', aliases: ['Indian Railways'] }));
  const central = { ...nit, id: 'identified', buyer: 'Indian Railways' };
  const archive = makeCatalogue([...decoys, central], '2026-12-11');
  assert.deepEqual(archive.search({ scope: 'national', district: 'Saharsa' }).items.map(t => t.id), [central.id]);
  assert.equal(archive.search({ scope: 'national', ids: decoys.map(t => t.id) }).total, 0);
  assert.equal(archive.searchBuyers({ scope: 'national', q: 'railways' }).items[0].count, 1);
});

test('imported Union issuer labels keep their exact spelling, counts and official route', () => {
  const isro = 'Indian Space Research Organisation';
  const institute = 'National Institute of Technology Srinagar';
  const names = [isro, isro, institute, 'ISRO', 'NIT Srinagar', isro + ' East', institute + ' Guest House'];
  const archive = makeCatalogue(names.map((buyer, i) => ({
    ...nit, buyer, id: 'issuer-' + i, aliases: ['ISRO', 'NIT Srinagar'],
  })), '2026-12-11');
  const scope = 'national';
  const choices = archive.searchBuyers({ scope, q: 'ISRO' });
  assert.deepEqual(choices.items, [{ name: isro, count: 2 }]);
  const result = archive.search({ scope, buyer: choices.items[0].name });
  assert.equal(result.total, choices.items[0].count);
  assert.equal(result.departmentPortal?.url, 'https://www.isro.gov.in/ISRO_EN/Tenders.html');
  assert.equal(archive.search({ buyer: isro }).total, 2);
  assert.equal(archive.search({ scope, buyer: 'ISRO' }).total, 0);
  assert.equal(archive.search({ buyer: 'ISRO' }).total, 1);
  assert.deepEqual(archive.searchBuyers({ scope, q: 'NIT Srinagar' }).items, [{ name: institute, count: 1 }]);
  assert.equal(archive.search({ scope, buyer: institute }).total, 1);
  assert.equal(archive.search({ scope }).total, 3);
  const empty = makeCatalogue([], '2026-12-11');
  for (const { name, count } of empty.searchBuyers({ scope }).items) {
    assert.equal(count, 0);
    assert.ok(empty.search({ scope, buyer: name }).departmentPortal);
  }
});

test('zero-count departments link to published destinations without creating archive hits', () => {
  for (const [q, url] of [['CPWD', 'https://etender.cpwd.gov.in/'], ['ireps', 'https://www.ireps.gov.in/'],
    ['isro', 'https://www.isro.gov.in/ISRO_EN/Tenders.html']]) {
    const found = scoped(q);
    assert.equal(found.total, 1);
    const { name, count } = found.items[0];
    assert.equal(count, 0);
    const result = search({ scope: 'national', buyer: name });
    assert.equal(result.departmentPortal?.url, url);
    assert.equal(result.total, 0);
    assert.equal(searchBuyers({ q: name }).total, 0);
  }
  assert.equal(scoped('IIT Kanpur').items[0].count, 4);
  assert.equal(run('buyer=Unknown').departmentPortal, undefined);
  assert.equal(searchBuyers({}).items.some(row => !row.count), false);
  assert.throws(() => parseBuyerQuery(new URLSearchParams('scope=x')), QueryError);
});

test('inclusive amount, deposit, effective closing day and district select one lot', () => {
  const select = 'ids=' + nit.id + '&estimateMin=136162606.00&estimateMax=136162606&emdMin=2361700' +
    '&emdMax=2361700&closingFrom=2026-06-22&closingTo=2026-06-22&issuedFrom=2026-04-30&issuedTo=2026-04-30';
  assert.equal(run(select + '&amended=1&lots=multiple&documents=linked').items[0].matchedLotId, '02');
  assert.equal(run(select + '&district=Darbhanga').total, 0);
  assert.equal(run(select + '&q=madrasa').total, 0);
  assert.equal(run('district=Saharsa&closingTo=2026-06-15').total, 0);
  assert.equal(run('district=Saharsa&emdMax=464000').total, 0);
  assert.equal(run('district=Saharsa&estimateMax=136162605.99').total, 0);
  assert.equal(run('district=Darbhanga&estimateMin=23192994.01').total, 0);
});

test('zero, unknown and unbounded money are separate in both directions', () => {
  const archive = makeCatalogue([0, 15.35, undefined].map((value, i) => ({
    ...nit, id: 'r' + i, lots: [{ ...nit.lots[0], estimate: value, emd: value }],
  })), '2026-12-11');
  for (const key of ['estimate', 'emd']) {
    function ids(q: string) { return archive.search(parse(q)).items.map(t => t.id); }
    assert.deepEqual(ids(key + 'Max=0'), ['r0']);
    assert.deepEqual(ids(key + 'Unknown=only'), ['r2']);
    assert.deepEqual(ids(key + 'Unknown=exclude'), ['r0', 'r1']);
    assert.deepEqual(ids(key + 'Min=15.35&' + key + 'Unknown=include'), ['r1', 'r2']);
    assert.deepEqual(ids(key + 'Min=0&' + key + 'Unknown=exclude'), ['r0', 'r1']);
  }
});

test('publication requires an issue day or matched trace, never a crawl or correction day', () => {
  assert.equal(run('publication=known').total, 3);
  assert.equal(run('publication=unknown').total, 15);
  assert.equal(run('issuedFrom=2026-05-01').total, 0);
  assert.equal(run('trace=available&issuedTo=2023-01-25').items[0].issued, '2023-01-25');
  const stale = makeCatalogue([{ ...nit, reference: 'Changed' }], '2026-12-11');
  assert.equal(stale.search({ publication: 'known' }).total, 0);
  assert.equal(stale.search({ trace: 'missing' }).total, 1);
  const issued = makeCatalogue([{ ...nit, id: 'earlier', issued: '2024-02-29' }], '2026-12-11');
  assert.equal(issued.search(parse('issuedTo=2024-02-29&trace=missing')).total, 1);
  assert.equal(run('lotStatus=withdrawn&deadline=known').total, 0);
  assert.equal(run('lotStatus=cancelled&deadline=unknown').total, 1);
  assert.equal(run('documents=missing').items[0].id, 'meghalaya-boats-52433');
  assert.equal(run('lotStatus=unmarked').total, 16);
  assert.equal(run('lots=multiple').total, 4);
});

test('submission starts require their own lot citation and never borrow publication dates', () => {
  const result = run('startFrom=2023-01-01');
  assert.equal(result.hasSubmissionStarts, false);
  assert.equal(result.total, 0);
  const second = { ...nit.lots[1], submissionStart: '2026-05-02T09:00',
    submissionStartEvidence: { url: 'https://example.invalid/notice', label: 'Start of submissions' } };
  const make = (lot: typeof nit.lots[number]) =>
    makeCatalogue([{ ...nit, lots: [nit.lots[0], lot] }], '2026-12-11');
  const archive = make(second);
  const range = parse('startFrom=2026-05-02&startTo=2026-05-02');
  assert.equal(archive.search(range).hasSubmissionStarts, true);
  assert.equal(archive.search(range).items[0].matchedLotId, '02');
  assert.equal(archive.search({ ...range, district: 'Darbhanga' }).total, 0);
  assert.equal(archive.search({ ...range, issuedFrom: '2026-05-01' }).total, 0);
  assert.equal(archive.search({ ...range, closingTo: '2026-06-10' }).total, 0);
  assert.equal(archive.search({ startTo: '2026-05-01' }).total, 0);
  for (const patch of [{ submissionStartEvidence: undefined }, { submissionStart: undefined },
    { submissionStart: '2026-03-32' }, { submissionStart: '2026-06-22T15:01' },
    { submissionStartEvidence: { label: 'Unknown', url: 'javascript:void(0)' } }]) {
    assert.throws(() => make({ ...second, ...patch }), /submission start/);
  }
});

test('invalid, contradictory and repeated filters fail closed', () => {
  for (const qs of ['scope=Union', 'scope=national&scope=national', 'estimateMin=-1', 'estimateMax=1e6',
    'estimateMin=NaN', 'estimateMax=1,000', 'emdMax=1.234', 'emdMin=99999999999999',
    'estimateMin=2&estimateMax=1', 'emdMin=1&emdMax=0', 'estimateMin=0&estimateUnknown=only',
    'closingFrom=2026-02-29', 'issuedTo=2026-04-31', 'startTo=0000-01-01', 'issuedFrom=2026-1-01',
    'closingTo=2026-04-30&closingFrom=2026-05-01', 'startFrom=2026-01-02&startTo=2026-01-01',
    'publication=unknown&issuedFrom=2000-03-14', 'deadline=unknown&closingTo=2026-04-30',
    'trace=verified', 'lotStatus=open', 'documents=constructor', 'lots=single&lots=multiple']) {
    assert.throws(() => parse(qs), QueryError, qs);
  }
});

test('a pre-existing value cursor neither skips nor repeats rows when a trace adds an issue date', () => {
  const query = { q: 'building', sort: 'value' } as const;
  const fingerprint = JSON.stringify([revision, 'building', null, null, null, false, 'value', null]);
  const cursor = '12.' + createHash('sha256').update(fingerprint).digest('base64url').slice(0, 20);
  const first = search(query);
  assert.equal(first.next, cursor);
  assert.equal(first.items.at(-1)?.id, 'bsbccl-rfp14-2026');
  const second = search({ ...query, cursor });
  assert.equal(second.next, null);
  assert.deepEqual(second.items.map(t => [t.id, t.issued]), [
    ['nlsiu-academic-2025', '2025-02-28'], ['nlsiu-walkway-2023', '2023-01-25'],
  ]);
  assert.equal(new Set([...first.items, ...second.items].map(t => t.id)).size, first.total);
  assert.equal(search({ ...query, issuedTo: '2025-02-28' }).total, 2);
});

test('all extra fields bind a cursor to its result set even if the page happens to match', () => {
  const examples: Required<Pick<Query, typeof filterKeys[number] | 'scope'>> = {
    scope: 'national', estimateMin: 0, estimateMax: 200000000, estimateUnknown: 'include',
    emdMin: 0, emdMax: 5000000, emdUnknown: 'exclude', issuedFrom: '2020-01-01', issuedTo: '2030-05-01',
    closingFrom: '2026-01-01', closingTo: '2026-12-31', startFrom: '2026-01-01', startTo: '2026-12-31',
    lotStatus: 'unmarked', documents: 'linked', deadline: 'known', publication: 'known',
    lots: 'multiple', trace: 'missing',
  };
  const archive = makeCatalogue(Array.from({ length: 15 }, (_, i) => ({
    ...nit, id: 'n-' + i, issued: '2026-04-30', buyer: 'Indian Railways',
    lots: nit.lots.map(lot => ({ ...lot, submissionStart: '2026-05-01', submissionStartEvidence: lot.evidence[0] })),
  })), '2026-12-11');
  const cursor = archive.search({}).next!;
  for (const [key, value] of Object.entries(examples)) {
    const query = { [key]: value };
    assert.throws(() => archive.search({ ...query, cursor }), QueryError, key);
    const filtered = archive.search(query).next!;
    assert.equal(archive.search({ ...query, cursor: filtered }).items.length, 3);
    assert.throws(() => archive.search({ cursor: filtered }), QueryError, key);
  }
});
