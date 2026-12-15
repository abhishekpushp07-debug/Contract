import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Tender } from '../lib/catalogue.ts';

// Real handlers in live mode, a controlled clock and a temporary editions directory.
const dir = mkdtempSync(join(tmpdir(), 'contract-banner-'));
process.env.CONTRACT_ARCHIVE = 'live';
process.env.CONTRACT_EDITIONS_DIR = dir;
mock.timers.enable({ apis: ['Date'], now: 0 });
mock.method(console, 'error', () => {});
const { current } = await import('../lib/search.ts');
const { liveStatus, istStamp } = await import('../lib/banner.ts');
const tenders = await import('../app/api/v1/tenders/route.ts');
test.after(() => rmSync(dir, { recursive: true, force: true }));

const dated = (JSON.parse(readFileSync('data/sample.json', 'utf8')) as Tender[]).filter(t => t.lots.every(lot => !lot.status))
  .map(t => ({ ...t, lots: t.lots.map(lot => ({ ...lot, timeZone: 'IST' as const, deadline: lot.deadline ?? '2027-01-29T17:00' })) }));
const body = JSON.stringify(dated);

function publish(manifest: object) {
  writeFileSync(join(dir, 'e.json'), body);
  writeFileSync(join(dir, 'current.json'), JSON.stringify({
    edition: createHash('sha256').update(body).digest('hex'), file: 'e.json', count: dated.length, ...manifest,
  }));
  mock.timers.tick(30_000);
}
const search = () => tenders.GET(new Request('http://localhost/api/v1/tenders'));

test('before an edition loads the pinned sample is archive, with no live banner', async () => {
  const response = search();
  assert.equal((await response.json()).mode, 'archive');
  assert.equal(liveStatus(current().edition), undefined);
});

test('a live edition says live with its manifest time in IST', async () => {
  publish({ generated_at: '2026-12-15T08:02:30Z' });
  const response = search();
  assert.equal(response.headers.get('X-Edition-Source'), 'live');
  assert.equal((await response.json()).mode, 'live');
  assert.deepEqual(liveStatus(current().edition), {
    stale: false, updated: '15 Dec 2026, 13:32 IST', text: 'Live public listings · updated 15 Dec 2026, 13:32 IST',
  });
});

test('the IST conversion crosses midnight and uses the manifest, not the clock', () => {
  assert.equal(istStamp('2026-12-15T20:29:59Z'), '16 Dec 2026, 01:59 IST');
  assert.equal(istStamp('2026-12-31T18:30:00Z'), '1 Jan 2027, 00:00 IST');
  assert.equal(istStamp('not a time'), undefined);
});

test('replaying the same request gives identical output', async () => {
  const [one, two] = [search(), search()];
  assert.equal(await one.text(), await two.text());
  assert.deepEqual(liveStatus(current().edition), liveStatus(current().edition));
});

test('a stale edition never shows the live "updated" text', async () => {
  publish({ generated_at: '2026-12-15T08:02:30Z', stale_after: '1970-01-01T00:10:00Z' });
  const fresh = liveStatus(current().edition);
  assert.equal(fresh?.stale, false);
  mock.timers.tick(600_000);
  const response = search();
  assert.equal(response.headers.get('X-Edition-Refresh'), 'stale');
  const result = await response.json();
  assert.equal(result.total, 0);
  assert.equal(result.mode, 'live');
  const status = liveStatus(current().edition)!;
  assert.equal(status.stale, true);
  assert.equal(status.text, 'Live listings are being refreshed · currently unavailable');
  assert.doesNotMatch(status.text, /updated|IST|\d{4}/);
});
