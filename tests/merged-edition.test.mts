import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Tender } from '../lib/catalogue.ts';

// The merged edition and manifest live/editions.py writes from the GePNIC and Bihar fixture editions at
// 07:00 UTC on 20 December 2026. A Python test (live/tests/test_l06_04_merge.py) checks these exact bytes.
const edition = readFileSync('tests/fixtures/merged-edition.json');
const manifest = readFileSync('tests/fixtures/merged-current.json');
const digest = createHash('sha256').update(edition).digest('hex');

const dir = mkdtempSync(join(tmpdir(), 'contract-merged-'));
process.env.CONTRACT_ARCHIVE = 'live';
process.env.CONTRACT_EDITIONS_DIR = dir;
mock.timers.enable({ apis: ['Date'], now: Date.parse('2026-12-20T08:00:00Z') });
mock.method(console, 'error', () => {});
const { live } = await import('../lib/search.ts');
const tenders = await import('../app/api/v1/tenders/route.ts');
const buyerList = await import('../app/api/v1/buyers/route.ts');
test.after(() => rmSync(dir, { recursive: true, force: true }));

writeFileSync(join(dir, JSON.parse(manifest.toString()).file), edition);
writeFileSync(join(dir, 'current.json'), manifest);

const search = (query = '') => tenders.GET(new Request('http://localhost/api/v1/tenders' + query));
const ids = async (response: Response) => ((await response.json()).items as Tender[]).map(t => t.id);

test('the merged edition serves both sources, sorted by IST deadline', async () => {
  assert.equal(live, true);
  const response = search('?sort=deadline');
  assert.deepEqual(['X-Edition', 'X-Edition-Source', 'X-Edition-Refresh'].map(name => response.headers.get(name)), [digest, 'live', 'ok']);
  assert.deepEqual(await ids(response), ['gepnic-demo-2026_DEMO_100002_1', 'gepnic-demo-2026_DEMO_100001_1', 'bihar-900002',
    'gepnic-alt-2026_ALT_200001_1', 'bihar-900001', 'bihar-900008']);
});

test('a record of either source is found by its own reference and ID', async () => {
  assert.deepEqual(await ids(search('?q=900001')), ['bihar-900001']);
  assert.deepEqual(await ids(search('?q=2026_DEMO_100001_1')), ['gepnic-demo-2026_DEMO_100001_1']);
  const body = await buyerList.GET(new Request('http://localhost/api/v1/buyers')).json();
  assert.deepEqual(body.items.map((b: { name: string }) => b.name).sort(),
    ['Demo Roads Department', 'Demo Water Board', 'Demo Water Department', 'Government of Bihar']);
});

test('the merged manifest goes stale with its earliest source', async () => {
  mock.timers.tick(Date.parse('2026-12-20T12:00:00Z') - Date.now());
  const response = search();
  assert.equal(response.headers.get('X-Edition-Refresh'), 'stale');
  assert.equal((await response.json()).total, 0);
});
