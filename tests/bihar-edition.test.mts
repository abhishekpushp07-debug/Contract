import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Tender } from '../lib/catalogue.ts';

// The source edition and manifest live/eproc2_export.py writes from a synthetic Bihar state at 06:00 UTC
// on 20 December 2026. A Python test (live/tests/test_l06_03_export.py) checks these exact bytes.
const edition = readFileSync('tests/fixtures/bihar-edition.json');
const manifest = readFileSync('tests/fixtures/bihar-current.json');
const digest = createHash('sha256').update(edition).digest('hex');

const dir = mkdtempSync(join(tmpdir(), 'contract-bihar-'));
process.env.CONTRACT_ARCHIVE = 'live';
process.env.CONTRACT_EDITIONS_DIR = dir;
mock.timers.enable({ apis: ['Date'], now: Date.parse('2026-12-20T07:00:00Z') });
mock.method(console, 'error', () => {});
const { live } = await import('../lib/search.ts');
const tenders = await import('../app/api/v1/tenders/route.ts');
const tender = await import('../app/api/v1/tenders/[id]/route.ts');
test.after(() => rmSync(dir, { recursive: true, force: true }));

writeFileSync(join(dir, JSON.parse(manifest.toString()).file), edition);
writeFileSync(join(dir, 'current.json'), manifest);

const [road, water, root] = ['bihar-900002', 'bihar-900001', 'bihar-900008'];
const search = (query = '') => tenders.GET(new Request('http://localhost/api/v1/tenders' + query));
const ids = async (response: Response) => ((await response.json()).items as Tender[]).map(t => t.id);

test('the Bihar edition is accepted, served as live and sorted by IST deadline', async () => {
  assert.equal(live, true);
  const response = search('?sort=deadline');
  assert.deepEqual(['X-Edition', 'X-Edition-Source', 'X-Edition-Refresh'].map(name => response.headers.get(name)), [digest, 'live', 'ok']);
  const body = await response.json();
  assert.equal(body.total, 3);
  assert.deepEqual((body.items as Tender[]).map(t => [t.id, t.lots[0].deadline]), [
    [road, '2026-12-22T15:30'], [water, '2026-12-24T17:00'], [root, '2026-12-30T11:00']]);
});

test('a tender is found by its portal reference or ID and carries department, division, the state and no district', async () => {
  assert.deepEqual(await ids(search('?q=DRD%2FDEMO%2FNIT-07%2F2026')), [road]);
  assert.deepEqual(await ids(search('?q=900001')), [water]);
  const one = await tender.GET(new Request('http://localhost/api/v1/tenders/' + road), { params: Promise.resolve({ id: road }) });
  const record: Tender = await one.json();
  assert.deepEqual([record.buyer, record.division, record.source, record.issued],
    ['Demo Roads Department', 'Demo Roads Division North', 'https://eproc2.bihar.gov.in/EPSV2Web/openarea/tenderListingPage.action', '2026-12-16']);
  assert.deepEqual([record.lots[0].state, record.lots[0].district, record.lots[0].city], ['Bihar', undefined, undefined]);
  assert.equal(record.lots[0].notes[1], 'Listed under Bihar: published on the Government of Bihar portal. The exact worksite is not confirmed.');
});

test('the state facet lists Bihar and the state filter keeps every Bihar tender', async () => {
  const body = await (search('?state=Bihar&sort=deadline')).json();
  assert.deepEqual([body.states, body.total, (body.items as Tender[]).map(t => t.id)], [['Bihar'], 3, [road, water, root]]);
  assert.deepEqual([(await (search('?state=Delhi')).json()).total, (await (search('?state=bihar')).json()).total], [0, 0]);
  assert.deepEqual(await ids(search('?q=bihar%20water')), [water]);
});

test('a Bihar lot that names its district fills the district facet and the district filter', async () => {
  // The same edition with L10.10 districts on two lots: an edition is its bytes, so it gets its own digest and file.
  const records = JSON.parse(edition.toString()) as Tender[];
  records.find(t => t.id === road)!.lots[0].district = 'Madhepura';
  records.find(t => t.id === water)!.lots[0].district = 'West Champaran';
  const bytes = Buffer.from(JSON.stringify(records));
  const sum = createHash('sha256').update(bytes).digest('hex');
  const file = `bihar-${sum.slice(0, 16)}.json`;
  writeFileSync(join(dir, file), bytes);
  writeFileSync(join(dir, 'current.json'), JSON.stringify({ ...JSON.parse(manifest.toString()), edition: sum, file }));
  mock.timers.tick(31_000);  // past the refresh interval
  await ids(search());       // this request starts the refresh
  const facet = async (query: string) => (await search(query).json()).districts as { state: string; district: string }[];
  assert.deepEqual((await facet('?state=Bihar')).map(d => [d.state, d.district]), [['Bihar', 'Madhepura'], ['Bihar', 'West Champaran']]);
  assert.deepEqual(await ids(search('?state=Bihar&district=Madhepura')), [road]);
  assert.deepEqual(await ids(search('?state=Bihar&district=west%20champaran')), [water]);
  assert.deepEqual(await ids(search('?state=Bihar&district=Patna')), []);
  writeFileSync(join(dir, 'current.json'), manifest);
});

test('a tender leaves the API at its IST deadline, and every one at stale_after', async () => {
  // A newer manifest for the same edition moves stale_after on; the site drops each lot by itself.
  writeFileSync(join(dir, 'current.json'), JSON.stringify({ ...JSON.parse(manifest.toString()),
    generated_at: '2026-12-22T00:00:00Z', stale_after: '2026-12-22T12:00:00Z' }));
  mock.timers.tick(Date.parse('2026-12-22T10:00:00Z') - Date.now());  // 15:30 IST
  assert.deepEqual(await ids(search('?sort=deadline')), [water, root]);
  mock.timers.tick(Date.parse('2026-12-22T12:00:00Z') - Date.now());
  assert.equal(search().headers.get('X-Edition-Refresh'), 'stale');
});
