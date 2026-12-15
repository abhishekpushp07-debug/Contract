import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { about, discover, note, portals, status, text, within } from './support/render.mts';
import { liveStatus } from '../lib/banner.ts';
import { makeCatalogue, search, statePaths } from '../lib/search.ts';
import type { Tender } from '../lib/catalogue.ts';

const records = JSON.parse(readFileSync('data/sample.json', 'utf8')) as Tender[];
const NOW = Date.parse('2026-12-15T09:00:00Z');
const edition = { digest: 'x', source: 'live' as const, refreshFailed: false, generatedAt: '2026-12-15T08:02:30Z', staleAfter: Date.parse('2026-12-15T14:02:30Z') };
const fresh = liveStatus(edition, NOW)!;
const stale = liveStatus({ ...edition, stale: true }, NOW)!;
const liveResults = makeCatalogue(records, '2026-12-15', 'live').search({});
const staleResults = makeCatalogue([], '2026-12-15', 'live', true).search({});

test('the live Discover page names the edition time in IST and nothing about an archive', () => {
  const page = text(discover({ initial: liveResults, statePaths, live: fresh }));
  assert.match(page, /Live public listings · updated 15 Dec 2026, 13:32 IST/);
  assert.match(page, /Showing the first page of live listings\. Search opens the JSON API\./);
  assert.doesNotMatch(page, /Archived|No live listings|archive/);
});

test('the archive Discover page is unchanged', () => {
  const page = text(discover({ initial: search({}), statePaths }));
  assert.match(page, /Archived sample · 11 Dec 2026 UTC · No live listings/);
  assert.match(page, /Showing the first archive page\. Search opens the JSON archive\./);
  assert.equal(text(status({ inSaved: true, asOf: '2026-12-11' })).trim(), 'Saved in this browser · Archived records only');
  assert.match(text(about({ total: 18, asOf: '2026-12-11' })), /This archive contains 18 records as of 11 Dec 2026 UTC\. Live coverage and the national share of tenders captured are unknown\./);
});

test('the Saved line and About text are live-aware', () => {
  assert.equal(text(status({ live: fresh, inSaved: true, asOf: '2026-12-15' })).trim(), 'Saved in this browser · Current listings only');
  assert.equal(text(about({ live: fresh, total: 18, asOf: '2026-12-15' })).trim(),
    'This live edition was generated 15 Dec 2026, 13:32 IST and has 18 records with a deadline still ahead. The national share of tenders captured is unknown.');
  assert.equal(text(about({ live: stale, total: 0, asOf: '2026-12-15' })).trim(),
    'The last live edition (generated 15 Dec 2026, 13:32 IST) has expired (since 15 Dec 2026, 19:32 IST). No live listings are shown.');
});

test('a stale search body shows unavailable, never "No matches" or a fresh time', () => {
  assert.equal(staleResults.stale, true);
  assert.equal(liveResults.stale, undefined);
  // The page was served fresh; the open tab then received a stale search body.
  const page = text(discover({ initial: staleResults, statePaths, live: fresh }));
  assert.match(page, /Live listings unavailable · the last edition has expired/);
  assert.match(page, /Live listings unavailable The last edition has expired, so no listings are shown\./);
  assert.doesNotMatch(page, /No matches|updated|Live public listings/);
  assert.match(page, /Unavailable/);
});

test('live wording across the detail, filters, watches and coverage never says archive', () => {
  const tender = { ...records[0], matchedLotId: records[0].lots[0].id };
  for (const [module, name, props] of [
    ['records', 'TenderDetail', { tender, lotId: '', onLot() {}, onBuyer() {}, saved: false, onSave() {} }],
    ['filters', 'default', { initial: {}, hasSubmissionStarts: false, onApply() {} }],
    ['watches', 'WatchPanel', { criteria: {}, items: [], inSaved: false }],
  ] as const) {
    const live = text(within(true, module, name, props)), archive = text(within(false, module, name, props));
    assert.doesNotMatch(live, /archiv/i, module);
    assert.match(archive, /archiv/i, module);
  }
});

test('the portals directory stops saying there are no live listings in live mode', () => {
  assert.match(text(portals(false)), /No live listings/);
  assert.equal(text(note(false)).trim(), 'This partial directory is dated 12 Dec 2026. Counts refer to links. We do not monitor availability or collect live notices from these sites.');
  const live = text(portals(true));
  assert.doesNotMatch(live, /No live listings/);
  assert.match(live, /Directory · 12 Dec 2026 · Reviewed separately from live listings/);
  assert.equal(text(note(true)).trim(), 'This partial directory is dated 12 Dec 2026. Counts refer to links. Live listings on the Discover page come from public portal pages. This directory is reviewed separately and does not show whether a portal is available.');
});
