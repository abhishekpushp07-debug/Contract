import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { text, within } from './support/render.mts';
import type { Tender } from '../lib/catalogue.ts';

const base = (JSON.parse(readFileSync('data/sample.json', 'utf8')) as Tender[])[0];
const issued = '2026-11-02';
const bare = (): Tender => {
  const { estimate, deadline, state, city, district, workDistricts, submissionStart, submissionStartEvidence, ...lot } = base.lots[0] as never as Record<string, unknown>;
  void estimate; void deadline; void state; void city; void district; void workDistricts; void submissionStart; void submissionStartEvidence;
  return { ...base, issued: undefined, matchedLotId: undefined, lots: [{ ...lot, status: undefined, changes: [], timeZone: 'IST' }] } as never;
};
const full = (): Tender => ({ ...base, issued, matchedLotId: undefined, lots: [{ ...base.lots[0], status: undefined, changes: [], timeZone: 'IST',
  estimate: 6183000, deadline: '2026-12-30T17:00', state: 'Bihar', city: 'Patna', district: undefined, workDistricts: undefined,
  submissionStart: '2026-12-20T10:00', submissionStartEvidence: base.lots[0].evidence[0] }] }) as never;
const props = (tender: Tender) => ({ tender, saved: false, onSave() {}, onOpen() {}, statePaths: {}, lotId: '', onLot() {}, onBuyer() {} });

for (const live of [false, true]) {
  test(`a lot the portal published nothing for reads neutrally (live=${live})`, () => {
    const card = text(within(live, 'records', 'ResultCard', props(bare())));
    const detail = text(within(live, 'records', 'TenderDetail', props(bare())));
    for (const page of [card, detail]) {
      assert.doesNotMatch(page, /unconfirmed/i);
      assert.match(page, /Estimated value Not published/);
      assert.match(page, /Submission deadline Not published/);
      assert.doesNotMatch(page, /Issued|Bid submission start/);
    }
    assert.match(card, /Location not published/);
    assert.match(detail, /Location not published/);
  });

  test(`a lot with every value still shows each of them (live=${live})`, () => {
    const card = text(within(live, 'records', 'ResultCard', props(full())));
    const detail = text(within(live, 'records', 'TenderDetail', props(full())));
    assert.match(card, /Issued 2 Nov 2026 · Bid submission start 20 Dec 2026/);
    assert.match(detail, /Bid submission start · 20 Dec 2026/);
    for (const page of [card, detail]) {
      assert.match(page, /₹61,83,000/);
      assert.match(page, /30 Dec 2026/);
      assert.doesNotMatch(page, /unconfirmed|not published/i);
    }
    assert.match(card, /Patna, Bihar/);
  });
}

// L10.17: a lot with no file says so plainly; nothing reads "confirmed".
for (const live of [false, true]) {
  test(`a lot with no file says no file is attached (live=${live})`, () => {
    const empty = (): Tender => ({ ...bare(), lots: [{ ...bare().lots[0], evidence: [] }] }) as never;
    const card = text(within(live, 'records', 'ResultCard', props(empty())));
    const detail = text(within(live, 'records', 'TenderDetail', props(empty())));
    assert.match(card, /No file attached/);
    assert.match(detail, live ? /No document is attached to this lot\./ : /This archive holds no document for this lot\./);
    for (const page of [card, detail]) assert.doesNotMatch(page, /confirmed/i);
  });
}

// L10.20: a lot whose state is known and district is not shows the state alone, with no "(state or UT only)".
for (const live of [false, true]) {
  test(`a state-only lot shows just the state (live=${live})`, () => {
    const lot = { ...full().lots[0], state: 'Uttar Pradesh', city: undefined, district: undefined, workDistricts: undefined };
    const tender = { ...full(), lots: [lot] } as never as Tender;
    const card = text(within(live, 'records', 'ResultCard', { ...props(tender), statePaths: { 'Uttar Pradesh': '/worksites/in-up' } }));
    assert.match(card, /Uttar Pradesh/);
    assert.doesNotMatch(card, /state or UT only|unconfirmed/i);
  });
}
