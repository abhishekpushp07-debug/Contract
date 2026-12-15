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
mock.timers.enable({ apis: ['Date'], now: Date.parse('2026-12-15T09:00:00Z') });
mock.method(console, 'error', () => {});
const { current } = await import('../lib/search.ts');
const { liveStatus, istStamp, expired, asStale } = await import('../lib/banner.ts');
const tenders = await import('../app/api/v1/tenders/route.ts');
test.after(() => rmSync(dir, { recursive: true, force: true }));

const dated = (JSON.parse(readFileSync('data/sample.json', 'utf8')) as Tender[]).filter(t => t.lots.every(lot => !lot.status))
  .map(t => ({ ...t, lots: t.lots.map(lot => ({ ...lot, timeZone: 'IST' as const, deadline: '2027-01-29T17:00' })) }));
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

test('a closed lot leaves the view but the answer still says live and not stale', async () => {
  const early = dated.map((t, i) => i ? t : { ...t, lots: t.lots.map(lot => ({ ...lot, deadline: '2026-12-15T20:00' })) });
  writeFileSync(join(dir, 'early.json'), JSON.stringify(early));
  writeFileSync(join(dir, 'current.json'), JSON.stringify({
    edition: createHash('sha256').update(JSON.stringify(early)).digest('hex'), file: 'early.json', count: early.length,
    generated_at: '2026-12-15T08:02:30Z',
  }));
  mock.timers.tick(30_000);
  const before = await search().json();
  mock.timers.tick(12 * 3600_000);
  const after = await search().json();
  assert.equal(after.mode, 'live');
  assert.equal(after.stale, undefined);
  assert.equal(after.total, before.total - 1);
});

test('the IST conversion crosses midnight and uses the manifest, not the clock', () => {
  assert.equal(istStamp('2026-12-15T20:29:59Z'), '16 Dec 2026, 01:59 IST');
  assert.equal(istStamp('2026-12-31T18:30:00Z'), '1 Jan 2027, 00:00 IST');
  assert.equal(istStamp('not a time'), undefined);
});

test('the IST stamp does not depend on the host time zone', () => {
  const zone = process.env.TZ;
  for (const tz of ['Asia/Kolkata', 'America/Los_Angeles', 'Pacific/Kiritimati']) {
    process.env.TZ = tz;
    assert.equal(istStamp('2026-12-15T08:02:30Z'), '15 Dec 2026, 13:32 IST', tz);
  }
  if (zone === undefined) delete process.env.TZ; else process.env.TZ = zone;
});

test('an impossible or future manifest time is shown without a time', () => {
  const live = { digest: 'x', source: 'live' as const, refreshFailed: false };
  const now = Date.parse('2026-12-15T09:00:00Z');
  assert.equal(istStamp('2026-02-30T00:00:00Z'), undefined);
  assert.equal(istStamp('2026-13-01T00:00:00Z'), undefined);
  assert.equal(istStamp('2026-12-15T25:00:00Z'), undefined);
  assert.deepEqual(liveStatus({ ...live, generatedAt: '2026-02-30T00:00:00Z' }, now), { stale: false, text: 'Live public listings' });
  assert.deepEqual(liveStatus({ ...live, generatedAt: '2026-12-15T09:05:01Z' }, now), { stale: false, text: 'Live public listings' });
  assert.equal(liveStatus({ ...live, generatedAt: '2026-12-15T09:05:00Z' }, now)?.updated, '15 Dec 2026, 14:35 IST');
  assert.doesNotMatch(liveStatus({ ...live, generatedAt: '2026-12-15T23:00:00Z', stale: true }, now)!.text, /IST|updated/);
});

test('a page open past stale_after goes stale on its own', () => {
  const live = { digest: 'x', source: 'live' as const, refreshFailed: false, generatedAt: '2026-12-15T08:02:30Z', staleAfter: Date.parse('2026-12-15T14:00:00Z') };
  const shown = liveStatus(live, Date.parse('2026-12-15T09:00:00Z'))!;
  assert.equal(shown.staleAt, live.staleAfter);
  assert.equal(expired(shown, undefined, live.staleAfter - 1), false);
  assert.equal(expired(shown, undefined, live.staleAfter), true);
  assert.equal(expired(shown, true, 0), true);
  assert.equal(expired(undefined, true, 0), false);
  assert.equal(asStale(shown).text, 'Live listings unavailable · the last edition has expired');
  assert.equal(asStale(shown).staleAt, undefined);
});

test('replaying the same request gives identical output', async () => {
  const [one, two] = [search(), search()];
  assert.equal(await one.text(), await two.text());
  assert.deepEqual(liveStatus(current().edition), liveStatus(current().edition));
});

test('a stale edition never shows the live "updated" text', async () => {
  publish({ generated_at: '2026-12-15T08:02:30Z', stale_after: '2026-12-16T09:10:00Z' });
  const fresh = liveStatus(current().edition);
  assert.equal(fresh?.stale, false);
  mock.timers.tick(Math.max(0, Date.parse('2026-12-16T09:10:00Z') - Date.now()));
  const response = search();
  assert.equal(response.headers.get('X-Edition-Refresh'), 'stale');
  const result = await response.json();
  assert.equal(result.total, 0);
  assert.equal(result.mode, 'live');
  const status = liveStatus(current().edition)!;
  assert.equal(status.stale, true);
  assert.equal(status.text, 'Live listings unavailable · the last edition has expired');
  assert.equal(result.stale, true);
  assert.equal((await search().json()).stale, true);
  assert.doesNotMatch(status.text, /updated|IST|\d{4}|refresh/);
});
