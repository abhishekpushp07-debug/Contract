import test from 'node:test';
import assert from 'node:assert/strict';
import { GET as route } from '../app/api/v1/completeness/route.ts';
import { makeCatalogue, findTender, parseQuery, statePaths } from '../lib/search.ts';
import { completeness, centralLimit, centralUnread, isCentral } from '../lib/completeness.ts';
import { nationalDepartments } from '../lib/national.ts';
import type { Tender, Lot } from '../lib/catalogue.ts';
import './support/render.mts';
import { renderToStaticMarkup } from 'react-dom/server';
import React from 'react';

const base = findTender('bsbccl-nit04-2026')!;
const BIHAR = 'Documents published with this tender on Bihar eProcurement: a.pdf (PDF, 1 MiB). Download them from the tender\'s page on the portal.';
const GEPNIC = 'Documents published with this tender on the portal: b.pdf (PDF, 2 MiB). Download them from the tender\'s page on the portal.';
const lot = (id: string, extra: Partial<Lot> = {}): Lot => ({ id, title: 'Work ' + id, changes: [], evidence: base.lots[0].evidence, notes: [], ...extra });
const tender = (id: string, buyer: string, lots: Lot[]): Tender => ({ ...base, id, reference: id, buyer, aliases: [], lots });
const RAIL = 'Indian Railways', CPWD = 'Central Public Works Department (CPWD)';
const records = [
  tender('t1', 'Bihar Roads', [
    lot('1', { state: 'Bihar', district: 'Patna', estimate: 10, emd: 1, notes: [BIHAR] }),
    lot('2', { state: 'Bihar', estimate: 20 }),
    lot('3', { state: 'Bihar', district: 'Gaya', notes: [GEPNIC] }),
  ]),
  tender('t2', 'Bihar Water', [lot('1', { state: 'Bihar', district: 'Patna', emd: 5 })]),
  tender('t3', 'Kerala PWD', [lot('1', { state: 'Kerala', district: 'Idukki', estimate: 7, emd: 1 }), lot('2', { state: 'Kerala', notes: ['Documents are elsewhere'] })]),
  tender('t4', RAIL, [lot('1', { state: 'Kerala', estimate: 3, notes: [GEPNIC] }), lot('2', { state: 'Bihar', estimate: 4 }), lot('3', { state: 'Bihar' })]),
  tender('t5', RAIL, [lot('1', { state: 'Bihar', notes: [BIHAR] })]),
  tender('t6', CPWD, [lot('1', { state: 'Assam', estimate: 1 })]),
  tender('t7', 'Nowhere Ltd', [lot('1', {})]),
];
const cat = () => makeCatalogue(records, '2026-12-12');

test('counts per state are of lots; tenders count once; both document wordings are found', () => {
  const c = completeness(cat().search);
  assert.equal(c.asOf, '2026-12-12');
  assert.deepEqual(c.states, [
    { state: 'Bihar', tenders: 4, lots: 7, withDistrict: 3, withEstimate: 3, withEmd: 2, withDocuments: 3, departments: 3 },
    { state: 'Kerala', tenders: 2, lots: 3, withDistrict: 1, withEstimate: 2, withEmd: 1, withDocuments: 1, departments: 2 },
    { state: 'Assam', tenders: 1, lots: 1, withDistrict: 0, withEstimate: 1, withEmd: 0, withDocuments: 0, departments: 1 },
  ]);
});

test('central buyers: only national departments, ordered by tenders then name, states distinct', () => {
  const c = completeness(cat().search);
  assert.deepEqual(c.central, [
    { buyer: RAIL, tenders: 2, lots: 4, withEstimate: 2, withDocuments: 2, states: 2 },
    { buyer: CPWD, tenders: 1, lots: 1, withEstimate: 1, withDocuments: 0, states: 1 },
  ]);
  assert.equal(centralLimit, 30);
  assert.ok(nationalDepartments.size <= centralLimit);
});

test('L11.14 central buyers also come from the central portals; a local body there and a state portal do not', () => {
  const on = (id: string, buyer: string, source: string, lots: Lot[]): Tender => ({ ...tender(id, buyer, lots), source });
  const c = completeness(makeCatalogue([
    on('n1', 'National Highways Authority of India', 'https://etenders.gov.in/', [lot('1', { estimate: 9 }), lot('2', { state: 'Bihar' })]),
    on('n2', 'National Highways Authority of India', 'https://etenders.gov.in/', [lot('1', { state: 'Kerala', notes: [GEPNIC] })]),
    on('m1', 'Ministry of Road Transport and Highways', 'https://eprocure.gov.in/', [lot('1', { state: 'Bihar' })]),
    on('c1', 'Northern Coalfields Limited', 'https://coalindiatenders.nic.in/', [lot('1', {})]),
    on('f1', 'Military Engineer Services', 'https://defproc.gov.in/nicgep/app', [lot('1', { state: 'Punjab' })]),
    on('o1', 'Indian Oil Corporation Limited', 'https://iocletenders.nic.in/nicgep/app', [lot('1', {})]),
    on('t1', 'NTPC Limited', 'https://eprocurentpc.nic.in/nicgep/app', [lot('1', {})]),
    on('b1', 'Bharat Electronics Limited', 'https://eprocurebel.co.in/nicgep/app', [lot('1', {})]),
    on('p1', 'Bihar Rural Road Development Agency', 'https://pmgsytendersbih.gov.in/nicgep/app', [lot('1', { state: 'Bihar' })]),
    on('j1', 'Public Works Department J and K', 'https://jktenders.gov.in/nicgep/app', [lot('1', { state: 'Jammu and Kashmir' })]),
    on('d1', 'Municipal Corporation of Delhi', 'https://etenders.gov.in/', [lot('1', { state: 'Delhi' })]),
    on('s1', 'Directorate of Local Bodies UP', 'https://etender.up.nic.in/', [lot('1', { state: 'Uttar Pradesh' })]),
    on('x1', 'Spoof', 'https://etenders.gov.in.example.com/', [lot('1', {})]),
  ], '2026-12-16').search);
  assert.deepEqual(c.central, [
    { buyer: 'National Highways Authority of India', tenders: 2, lots: 3, withEstimate: 1, withDocuments: 1, states: 2 },
    { buyer: 'Bharat Electronics Limited', tenders: 1, lots: 1, withEstimate: 0, withDocuments: 0, states: 0 },
    { buyer: 'Indian Oil Corporation Limited', tenders: 1, lots: 1, withEstimate: 0, withDocuments: 0, states: 0 },
    { buyer: 'Military Engineer Services', tenders: 1, lots: 1, withEstimate: 0, withDocuments: 0, states: 1 },
    { buyer: 'Ministry of Road Transport and Highways', tenders: 1, lots: 1, withEstimate: 0, withDocuments: 0, states: 1 },
    { buyer: 'Northern Coalfields Limited', tenders: 1, lots: 1, withEstimate: 0, withDocuments: 0, states: 0 },
    { buyer: 'NTPC Limited', tenders: 1, lots: 1, withEstimate: 0, withDocuments: 0, states: 0 },
  ]);
  assert.ok(centralUnread.some(([who]) => who === 'CPWD'));
});

test('totals cover the whole edition, including lots with no state', () => {
  assert.deepEqual(completeness(cat().search).totals,
    { tenders: 7, lots: 12, withDistrict: 4, withEstimate: 6, withEmd: 3, withDocuments: 4, states: 3, departments: 6 });
});

test('one all-matches search, kept per search function', () => {
  const { search } = cat();
  const seen: unknown[] = [];
  const spy = (q: ReturnType<typeof parseQuery>, all?: boolean) => (seen.push(all), search(q, all));
  const first = completeness(spy);
  assert.deepEqual(seen, [true]);
  assert.equal(completeness(spy), first);
  assert.deepEqual(seen, [true], 'a repeat runs no search');
  const other = (q: ReturnType<typeof parseQuery>, all?: boolean) => search(q, all);
  assert.notEqual(completeness(other), first);
  assert.deepEqual(completeness(other), first);
});

test('the route: JSON, CORS, ETag, 304, and any parameter is refused', async () => {
  const call = (qs = '', headers: Record<string, string> = {}) => Promise.resolve(route(new Request('http://localhost/api/v1/completeness' + qs, { headers })));
  const first = await call();
  assert.equal(first.status, 200);
  assert.match(first.headers.get('Content-Type')!, /application\/json/);
  assert.equal(first.headers.get('Access-Control-Allow-Origin'), '*');
  const body = await first.json();
  assert.deepEqual(Object.keys(body), ['asOf', 'states', 'central', 'totals']);
  assert.ok(body.states.length > 0);
  const again = await call('', { 'If-None-Match': first.headers.get('ETag')! });
  assert.equal(again.status, 304);
  for (const qs of ['?x=1', '?state=Bihar']) {
    const r = await call(qs);
    assert.equal(r.status, 400, qs);
    assert.equal(r.headers.get('Access-Control-Allow-Origin'), '*');
  }
});

const section = async (live: boolean) => {
  const { default: Section } = await import('../app/coverage/completeness.tsx');
  return renderToStaticMarkup(React.createElement(Section as never, { live, search: cat().search, statePaths: { Bihar: '/worksites/bihar' } } as never));
};

test('the section renders on a live site with floored percentages and state links, never on the archive', async () => {
  const live = await section(true);
  assert.match(live, /Completeness of the live data/);
  assert.match(live, /Counts of open lots in the data served now \(updated 2026-12-12\)\. A lot counts when the portal published that field and the crawler has read its detail page; the rest fill in as details are read\./);
  assert.match(live, /<a class="text-link" href="\/worksites\/bihar">Bihar<\/a>/);
  assert.match(live, /<th scope="row">Kerala<\/th>/, 'a state without a page is still listed');
  assert.match(live, /<td>42%<\/td>/, 'Bihar district: 3 of 7 lots is 42, not 43');
  assert.match(live, /Documents %/);
  assert.match(live, /Central buyers/);
  assert.equal(await section(false), '');
  assert.ok(statePaths.Bihar);
});

test('L10.33 every central PSU portal read since L10.33 makes its buyer central; a state PMGSY portal does not', () => {
  const at = (source: string): Tender => ({ ...tender('z', 'Demo Buyer', [lot('1', {})]), source });
  for (const host of ['eprocurentpc.nic.in', 'cpcletenders.nic.in', 'eprocurebel.co.in', 'eprocurebhel.co.in', 'eprocuregrse.co.in',
    'eprocuregsl.nic.in', 'eprocurehsl.nic.in', 'eprocuremdl.nic.in', 'eprocuremidhani.nic.in']) {
    assert.ok(isCentral(at(`https://${host}/nicgep/app`)), host);
  }
  for (const host of ['pmgsytendersbih.gov.in', 'pmgsytenders.gov.in', 'tenders.ladakh.gov.in', 'eprocurentpc.nic.in.example.com']) {
    assert.ok(!isCentral(at(`https://${host}/nicgep/app`)), host);
  }
});
