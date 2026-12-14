import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Tender } from '../lib/catalogue.ts';

// The edition and manifest live/gepnic_export.py writes from a synthetic L03 store at 08:00 UTC on
// 21 December 2026. A Python test (live/tests/test_l04_04_site.py) checks these exact bytes.
const edition = readFileSync('tests/fixtures/gepnic-edition.json');
const manifest = readFileSync('tests/fixtures/gepnic-current.json');
const sha256 = (bytes: Buffer | string) => createHash('sha256').update(bytes).digest('hex');
const digest = sha256(edition);

// Load the real handlers in live mode with a controlled clock and a temporary editions directory.
const dir = mkdtempSync(join(tmpdir(), 'contract-gepnic-'));
process.env.CONTRACT_ARCHIVE = 'live';
process.env.CONTRACT_EDITIONS_DIR = dir;
mock.timers.enable({ apis: ['Date'], now: Date.parse('2026-12-21T08:00:00Z') });
mock.method(console, 'error', () => {});
const { live } = await import('../lib/search.ts');
const tenders = await import('../app/api/v1/tenders/route.ts');
const tender = await import('../app/api/v1/tenders/[id]/route.ts');
test.after(() => rmSync(dir, { recursive: true, force: true }));

// Publish it as the exporter does: the edition file first, then current.json.
writeFileSync(join(dir, JSON.parse(manifest.toString()).file), edition);
writeFileSync(join(dir, 'current.json'), manifest);

const [laptops, drain, ward] = ['gepnic-demo-2026_DEMO_100002_1', 'gepnic-demo-2026_DEMO_100001_1',
  'gepnic-alt-2026_ALT_200001_1'];
const search = (query = '') => tenders.GET(new Request('http://localhost/api/v1/tenders' + query));
const items = async (response: Response) => (await response.json()).items as Tender[];
const ids = async (response: Response) => (await items(response)).map(t => t.id);

test('the exported edition is accepted and served as live', async () => {
  assert.equal(live, true);
  const response = search();
  assert.deepEqual(['X-Edition', 'X-Edition-Source', 'X-Edition-Refresh'].map(name => response.headers.get(name)),
    [digest, 'live', 'ok']);
  assert.equal((await response.json()).total, 3);
});

test('a text search finds a record by its portal tender ID or by its title', async () => {
  const byId = search('?q=2026_DEMO_100001_1');
  assert.equal(byId.headers.get('X-Edition-Source'), 'live');
  assert.deepEqual(await ids(byId), [drain]);
  assert.deepEqual(await ids(search('?q=2026_ALT_200001_1')), [ward]);
  assert.deepEqual(await ids(search('?q=2026_DEMO_100002_1')), [laptops]);
  assert.deepEqual(await ids(search('?q=laptops')), [laptops]);
});

test('the deadline sort orders records by their IST closing time', async () => {
  // Equal relevance puts the later issue first; the deadline sort puts the earlier closing first.
  assert.deepEqual(await ids(search('?q=drain')), [ward, drain]);
  assert.deepEqual(await ids(search('?q=drain&sort=deadline')), [drain, ward]);
  assert.deepEqual((await items(search('?sort=deadline'))).map(t => [t.id, t.lots[0].deadline]), [
    [laptops, '2026-12-21T17:30'], [drain, '2026-12-22T09:00'], [ward, '2026-12-24T11:00']]);
});

test('no record has a state or district, so no worksite facet appears', async () => {
  const body = await search().json();
  assert.deepEqual([body.states, body.districts], [[], []]);
  for (const t of body.items as Tender[]) {
    for (const lot of t.lots) assert.deepEqual([lot.state, lot.district, lot.city], [undefined, undefined, undefined]);
  }
  const one = await tender.GET(new Request('http://localhost/api/v1/tenders/' + drain), { params: Promise.resolve({ id: drain }) });
  assert.equal(one.headers.get('X-Edition-Source'), 'live');
  const record: Tender = await one.json();
  assert.deepEqual([record.source, record.buyer, record.division], ['https://etenders.demo.example/', 'Demo Water Board', 'Works Division']);
  assert.equal(search('?state=Maharashtra').status, 200);
  assert.equal((await search('?state=Maharashtra').json()).total, 0);
});

test('a deadline that has passed is never returned as open', async () => {
  // The manifest's stale_after is the earliest closing time: 12:00 UTC, 17:30 IST, for the laptops.
  mock.timers.tick(Date.parse('2026-12-21T11:59:59Z') - Date.now());
  assert.deepEqual(await ids(search('?sort=deadline')), [laptops, drain, ward]);
  mock.timers.tick(1000);
  const closed = search('?sort=deadline');
  assert.deepEqual(['X-Edition', 'X-Edition-Source', 'X-Edition-Refresh'].map(name => closed.headers.get(name)),
    [digest, 'live', 'stale']);
  // No live record, and not the bundled sample either.
  assert.deepEqual(await closed.json().then(body => [body.total, body.items]), [0, []]);
  const one = await tender.GET(new Request('http://localhost/api/v1/tenders/' + laptops), { params: Promise.resolve({ id: laptops }) });
  assert.equal(one.status, 404);
  mock.timers.tick(30 * 60_000);  // still nothing while no newer manifest arrives
  assert.equal((await search().json()).total, 0);
});

test('an empty edition is accepted and lists nothing', async () => {
  const empty = 'gepnic-' + sha256('[]').slice(0, 16) + '.json';
  writeFileSync(join(dir, empty), '[]');
  writeFileSync(join(dir, 'current.json'), JSON.stringify({ count: 0, edition: sha256('[]'), file: empty,
    generated_at: '2026-12-21T12:30:00Z', stale_after: '2026-12-21T18:30:00Z' }));
  mock.timers.tick(30_000);
  const response = search();
  assert.deepEqual(['X-Edition', 'X-Edition-Source', 'X-Edition-Refresh'].map(name => response.headers.get(name)),
    [sha256('[]'), 'live', 'ok']);
  assert.deepEqual(await response.json().then(body => [body.total, body.items, body.states]), [0, [], []]);
});
