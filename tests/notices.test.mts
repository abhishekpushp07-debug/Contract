import assert from 'node:assert/strict';
import { test } from 'node:test';
import type { Tender } from '../lib/catalogue.ts';
import { lotDetail, tenderDetail } from '../lib/notices.ts';
import { makeCatalogue } from '../lib/search.ts';
import directory from '../public/portals.json' with { type: 'json' };
import archive from '../data/sample.json' with { type: 'json' };

const catalogue = makeCatalogue(archive as Tender[], '2026-12-11');
const notice = catalogue.findTender('bsbccl-nit04-2026')!;
const selected = lotDetail(notice, '02')!;

test('The reviewed Bihar work uses the public listing, with no transaction or BOQ download', () => {
  const result = tenderDetail(notice, '02')!;
  assert.equal(result.mode, 'archive');
  assert.equal(result.matchedLotId, '02');
  assert.equal(result.lots.length, 1);
  assert.deepEqual(result.lots[0].detail, selected);
  assert.equal(selected.timeZone, 'IST');
  assert.equal(selected.deadlineStatus, 'recorded');
  assert.equal(selected.biddingRoute?.listingUrl, directory.entries.find(p => p.id === 'state-br')!.url);
  assert.equal(selected.biddingRoute?.destination, 'Bihar eProc2');
  assert.equal(selected.biddingRoute?.scope, 'listing');
  assert.equal(selected.biddingRoute?.transactionUrl, null);
  assert.match(selected.biddingRoute!.instructionsUrl, /04052026130035\.pdf#page=2$/);
  assert.equal(selected.boq?.status, 'unverified');
  assert.equal(selected.boq?.url, null);
  assert.equal(selected.documents.length, 1);
  assert.equal(selected.documents[0].access, 'source-only');
  assert.equal(selected.documents[0].filename, '04052026130035.pdf');
  assert.equal(selected.permalink, '/?tender=bsbccl-nit04-2026&lot=02');
  assert.deepEqual(result.lots[0].changes.map(c => [c.from, c.to]), [
    ['2026-06-10T15:00', '2026-06-15T15:00'], ['2026-06-15T15:00', '2026-06-22T15:00']
  ]);
  assert.deepEqual(tenderDetail(notice, '01')!.lots[0].changes, []);
  assert.equal(tenderDetail(notice, '2'), undefined);
  assert.equal(lotDetail(notice, '2'), undefined);
});

test('A shared URL, identifier or imported flag cannot authorize the route', () => {
  const modified = structuredClone(notice);
  modified.lots[1].changes[0].to = '2026-06-16T15:00';
  assert.equal(lotDetail(modified, '02')!.deadlineStatus, 'conflict');
  for (const item of [modified, {...notice, buyer: 'Other issuer'}, {...notice, reference: 'other'},
    {...notice, lots: [notice.lots[1]]}, {...notice, id: 'reissued'}]) {
    const detail = lotDetail(item, '02')!;
    assert.equal(detail.biddingRoute, null);
    assert.equal(detail.boq, null);
  }
});

test('All archive details keep public citations apart from source access and download rights', () => {
  for (const source of archive) {
    const tender = catalogue.findTender(source.id)!;
    const before = structuredClone(tender);
    for (const {id} of tender.lots) {
      const lot = tenderDetail(tender, id)!.lots[0];
      assert.deepEqual(before, tender);
      if (source.id !== notice.id) assert.equal(lot.detail.biddingRoute, null);
      if (lot.status) assert.equal(lot.detail.deadlineStatus, lot.status);
      assert.deepEqual(lot.detail.documents.map(d => d.url), lot.evidence.map(e => e.url));
      assert.ok(lot.detail.documents.every(d => d.access === 'source-only'));
    }
  }
  const input = structuredClone(notice);
  input.lots[1].evidence.push({url: 'https://docs.example/one%2Ftwo.pdf', label: 'Copy', access:'mirrored'});
  const copy = lotDetail(input, '02')!.documents.at(-1)!;
  assert.equal(copy.filename, null);
  assert.equal(copy.access, 'source-only');
});
