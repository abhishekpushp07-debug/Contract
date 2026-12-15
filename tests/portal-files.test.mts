import test from 'node:test';
import assert from 'node:assert/strict';
import sample from '../data/sample.json' with { type: 'json' };
import type { Lot, Tender } from '../lib/catalogue.ts';
import { documents, portalFileLine } from '../lib/cards.ts';
import { matchesLot } from '../lib/filters.ts';
import { makeCatalogue } from '../lib/search.ts';
import { text, within } from './support/render.mts';

type File = NonNullable<Lot['portalFiles']>[number];
const base = (sample as Tender[])[0];
const tender = (files: unknown, evidence = false): Tender => {
  const lot = { ...base.lots[0], id: 'notice', evidence: evidence ? base.lots[0].evidence : [], changes: [], portalFiles: files } as Lot;
  if (files === undefined) delete lot.portalFiles;
  return { ...base, id: 'portal-1', reference: 'PORTAL/REF/1', title: 'Synthetic works', lots: [lot] };
};
const build = (files: unknown) => makeCatalogue([tender(files)], '2026-12-15', 'live');
const one: File = { name: 'boq.pdf', kind: 'pdf', size: 1258291 };
const many = (n: number) => Array.from({ length: n }, (_, i) => ({ name: `f${i}.pdf`, kind: 'pdf' }));

test('valid portal file shapes are accepted, and a missing key is fine', () => {
  for (const files of [undefined, [one], many(12), [{ name: 'a', kind: 'file' }], [{ ...one, size: 0 }], [{ ...one, size: 2 ** 31 }],
    [{ name: 'x'.repeat(120), kind: 'zip' }], ['pdf', 'xls', 'xlsx', 'doc', 'docx', 'zip', 'rar', 'dwg', 'jpg', 'jpeg', 'png', 'file'].map(kind => ({ name: 'n.' + kind, kind }))]) {
    assert.doesNotThrow(() => build(files), JSON.stringify(files));
  }
});

test('invalid portal files are refused', () => {
  const bad: [string, unknown][] = [
    ['empty array', []], ['13 items', many(13)], ['not an array', 'boq.pdf'], ['null item', [null]],
    ['name of 121 chars', [{ name: 'x'.repeat(121), kind: 'pdf' }]], ['empty name', [{ name: '', kind: 'pdf' }]],
    ['untrimmed name', [{ name: ' a.pdf', kind: 'pdf' }]], ['slash in name', [{ name: 'a/b.pdf', kind: 'pdf' }]],
    ['backslash in name', [{ name: 'a\\b.pdf', kind: 'pdf' }]], ['control char', [{ name: 'a\nb.pdf', kind: 'pdf' }]],
    ['bad kind', [{ name: 'a.exe', kind: 'exe' }]], ['uppercase kind', [{ name: 'a.pdf', kind: 'PDF' }]],
    ['float size', [{ ...one, size: 1.5 }]], ['negative size', [{ ...one, size: -1 }]], ['huge size', [{ ...one, size: 2 ** 31 + 1 }]],
    ['string size', [{ ...one, size: '5' }]], ['extra key', [{ ...one, url: 'https://example.gov.in/a.pdf' }]],
    ['missing kind', [{ name: 'a.pdf' }]],
  ];
  for (const [label, files] of bad) assert.throws(() => build(files), /Invalid portal files in portal-1/, label);
});

test('the card counts portal files and says "No file confirmed" only with no files at all', () => {
  const lot = tender(many(4)).lots[0];
  assert.equal(documents(lot), '4 on portal');
  assert.equal(documents({ ...lot, portalFiles: undefined }), 'No file confirmed');
  assert.equal(documents({ ...lot, portalFiles: [one] }), '1 on portal');
  const linked = tender(many(2), true).lots[0];
  assert.match(documents(linked), /^\d+ (mirrored|source-only)( · \d+ source-only)? · 2 on portal$/);
});

test('portal file lines show the kind and size', () => {
  assert.equal(portalFileLine(one), "On the issuer's portal · PDF · 1.2 MB");
  assert.equal(portalFileLine({ name: 'a', kind: 'file' }), "On the issuer's portal · File");
  assert.equal(portalFileLine({ name: 'a', kind: 'dwg', size: 1 }), "On the issuer's portal · DWG · 1 KB");
  assert.equal(portalFileLine({ name: 'a', kind: 'dwg', size: 0 }), "On the issuer's portal · DWG · 0 KB");
  assert.equal(portalFileLine({ name: 'a', kind: 'xls', size: 1048575 }), "On the issuer's portal · XLS · 1024 KB");
  assert.equal(portalFileLine({ name: 'a', kind: 'xls', size: 1048576 }), "On the issuer's portal · XLS · 1.0 MB");
  assert.equal(portalFileLine({ name: 'a', kind: 'xls', size: 1205862 }), "On the issuer's portal · XLS · 1.1 MB");
  assert.equal(portalFileLine({ name: 'a', kind: 'xls', size: 1205863 }), "On the issuer's portal · XLS · 1.2 MB");
});

test('search finds a lot by a portal file name', () => {
  const catalogue = makeCatalogue([tender([{ name: 'Priceschedule7.pdf', kind: 'pdf' }]), { ...tender([one]), id: 'portal-2', reference: 'PORTAL/REF/2' }], '2026-12-15', 'live');
  assert.deepEqual(catalogue.search({ q: 'boq' }).items.map(t => t.id), ['portal-2']);
  assert.deepEqual(catalogue.search({ q: 'priceschedule7' }).items.map(t => t.id), ['portal-1']);
  assert.equal(catalogue.search({ q: 'nothingmatches' }).total, 0);
});

test('the documents filter still means linked evidence only', () => {
  const portalOnly = tender(many(3)).lots[0];
  assert.equal(matchesLot(portalOnly, { documents: 'linked' }), false);
  assert.equal(matchesLot(portalOnly, { documents: 'missing' }), true);
  assert.equal(matchesLot(tender(many(3), true).lots[0], { documents: 'linked' }), true);
  const catalogue = makeCatalogue([tender(many(3))], '2026-12-15', 'live');
  assert.equal(catalogue.search({ documents: 'linked' }).total, 0);
  assert.equal(catalogue.search({ documents: 'missing' }).total, 1);
});

test('the detail view lists portal files as non-link rows and drops the "no document" line', () => {
  const props = (t: Tender) => ({ tender: { ...t, matchedLotId: 'notice' }, lotId: '', onLot() {}, onBuyer() {}, saved: false, onSave() {} });
  const withFiles = within(true, 'records', 'TenderDetail', props(tender([one, { name: 'Notice.dwg', kind: 'dwg' }])));
  const page = text(withFiles);
  assert.match(page, /boq\.pdf/);
  assert.match(page, /On the issuer's portal · PDF · 1\.2 MB/);
  assert.match(page, /On the issuer's portal · DWG/);
  assert.match(page, /Download these files from the tender's page on the issuer's portal; this site does not hold copies\./);
  assert.doesNotMatch(page, /No document was confirmed/);
  assert.doesNotMatch(withFiles, /<a[^>]*>[^<]*<svg[^>]*file-text/);
  const without = text(within(true, 'records', 'TenderDetail', props(tender(undefined))));
  assert.match(without, /No document was confirmed for this lot\./);
  assert.doesNotMatch(without, /on the issuer's portal/i);
});
