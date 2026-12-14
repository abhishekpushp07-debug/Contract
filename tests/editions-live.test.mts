import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Tender } from '../lib/catalogue.ts';

// Load the real handlers in live mode with a controlled clock and a temporary editions directory.
const dir = mkdtempSync(join(tmpdir(), 'contract-live-'));
process.env.CONTRACT_ARCHIVE = 'live';
process.env.CONTRACT_EDITIONS_DIR = dir;
mock.timers.enable({ apis: ['Date'], now: 0 });
mock.method(console, 'error', () => {});
const { live } = await import('../lib/search.ts');
const tenders = await import('../app/api/v1/tenders/route.ts');
const tender = await import('../app/api/v1/tenders/[id]/route.ts');
test.after(() => rmSync(dir, { recursive: true, force: true }));

const sha256 = (bytes: Buffer | string) => createHash('sha256').update(bytes).digest('hex');
const sample = readFileSync('data/sample.json');
const id = 'bsbccl-nit04-2026';
// A live lot is served only until an IST deadline: give every lot one, without withdrawn tenders.
const dated = (JSON.parse(sample.toString('utf8')) as Tender[]).filter(t => t.lots.every(lot => !lot.status))
  .map(t => ({ ...t, lots: t.lots.map(lot => ({ ...lot, timeZone: 'IST' as const, deadline: lot.deadline ?? '2027-01-29T17:00' })) }));
const opened = JSON.stringify(dated);
const marked = JSON.stringify(dated.map(t => t.id === id ? { ...t, title: t.title + ' Quillwort' } : t));
const [archived, a, b] = [sha256(sample), sha256(opened), sha256(marked)];

function publish(name: string, body: Buffer | string, edition = sha256(body)) {
  writeFileSync(join(dir, name), body);
  writeFileSync(join(dir, 'current.json'), JSON.stringify({
    edition, file: name, generated_at: '2026-12-14T06:00:00Z', count: JSON.parse(body.toString()).length,
  }));
  mock.timers.tick(30_000);
}

const search = (query = '') => tenders.GET(new Request('http://localhost/api/v1/tenders' + query));
const edition = (response: Response) => ['X-Edition', 'X-Edition-Source', 'X-Edition-Refresh']
  .map(name => response.headers.get(name));

test('live mode serves the pinned sample as the archive until an edition loads', async () => {
  assert.equal(live, true);
  const response = search();
  assert.deepEqual(edition(response), [archived, 'archive', 'failed']);
  assert.equal((await response.json()).mode, 'archive');
});

test('a swap is served without a rebuild and refuses a cursor from the old edition', async () => {
  publish('a.json', opened);
  const first = search();
  assert.deepEqual(edition(first), [a, 'live', 'ok']);
  const { next } = await first.json();
  assert.equal(search('?cursor=' + next).status, 200);
  assert.equal((await search('?q=Quillwort').json()).total, 0);
  publish('b.json', marked);
  const found = search('?q=Quillwort');
  assert.deepEqual(edition(found), [b, 'live', 'ok']);
  assert.deepEqual((await found.json()).items.map((t: Tender) => t.id), [id]);
  const stale = search('?cursor=' + next);
  assert.equal(stale.status, 400);
  assert.deepEqual(await stale.json(), { error: 'This page belongs to a different search or snapshot. Start at the first page.' });
  assert.equal(stale.headers.get('X-Edition'), b);
});

test('a failed refresh keeps the last good edition and says so', async () => {
  publish('c.json', opened, sha256('another file'));
  const kept = search('?q=Quillwort');
  assert.deepEqual(edition(kept), [b, 'live', 'failed']);
  assert.equal((await kept.json()).total, 1);
});

test('one request keeps its edition when the manifest flips mid-request', async () => {
  publish('b.json', marked);
  let resume!: (params: { id: string }) => void;
  const pending = tender.GET(new Request('http://localhost/api/v1/tenders/' + id), {
    params: new Promise(resolve => { resume = resolve; }),
  });
  // The handler is waiting for its route parameters. Publish edition A meanwhile.
  publish('a.json', opened);
  resume({ id });
  const response = await pending;
  assert.equal(response.headers.get('X-Edition'), b);
  assert.match((await response.json()).title, /Quillwort$/);
  const after = await tender.GET(new Request('http://localhost/api/v1/tenders/' + id), { params: Promise.resolve({ id }) });
  assert.equal(after.headers.get('X-Edition'), a);
  assert.doesNotMatch((await after.json()).title, /Quillwort/);
});
