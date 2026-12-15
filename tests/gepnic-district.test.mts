import test, { mock } from 'node:test';
import assert from 'node:assert/strict';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Tender } from '../lib/catalogue.ts';

// L10.13: a GePNIC lot whose work item PIN code gives state Kerala and district Kannur (live/gepnic_export.py,
// PIN areas © GeoNames, CC BY 4.0). It is the exporter's fixture edition with two lots given a state and district.
const records = JSON.parse(readFileSync('tests/fixtures/gepnic-edition.json', 'utf8')) as Tender[];
const [laptops, drain, ward] = records.map(t => t.id);
Object.assign(records[0].lots[0], { state: 'Kerala', district: 'Kannur' });
Object.assign(records[1].lots[0], { state: 'Kerala' });
Object.assign(records[2].lots[0], { state: 'Uttar Pradesh', district: 'Gautam Buddha Nagar' });
const edition = Buffer.from(JSON.stringify(records));
const digest = createHash('sha256').update(edition).digest('hex');
const file = `gepnic-${digest.slice(0, 16)}.json`;

const dir = mkdtempSync(join(tmpdir(), 'contract-gepnic-district-'));
process.env.CONTRACT_ARCHIVE = 'live';
process.env.CONTRACT_EDITIONS_DIR = dir;
mock.timers.enable({ apis: ['Date'], now: Date.parse('2026-12-21T08:00:00Z') });
mock.method(console, 'error', () => {});
const tenders = await import('../app/api/v1/tenders/route.ts');
test.after(() => rmSync(dir, { recursive: true, force: true }));
writeFileSync(join(dir, file), edition);
writeFileSync(join(dir, 'current.json'), JSON.stringify({ count: records.length, edition: digest, file,
  generated_at: '2026-12-21T08:00:00Z', stale_after: '2026-12-21T14:00:00Z' }));

const search = (query = '') => tenders.GET(new Request('http://localhost/api/v1/tenders' + query));
const ids = async (response: Response) => ((await response.json()).items as Tender[]).map(t => t.id);

test('a GePNIC lot with state Kerala and district Kannur fills the state and district facets', async () => {
  const body = await search('?state=Kerala').json();
  assert.deepEqual(body.states, ['Kerala', 'Uttar Pradesh']);
  assert.deepEqual((body.districts as { state: string; district: string }[]).map(d => [d.state, d.district]), [['Kerala', 'Kannur']]);
  assert.deepEqual(await ids(search('?state=Kerala&sort=deadline')), [laptops, drain]);
});

test('the district filter keeps only the lots in that district', async () => {
  assert.deepEqual(await ids(search('?state=Kerala&district=Kannur')), [laptops]);
  assert.deepEqual(await ids(search('?state=Kerala&district=kannur')), [laptops]);
  assert.deepEqual(await ids(search('?state=Kerala&district=Wayanad')), []);
  assert.deepEqual(await ids(search('?state=Uttar%20Pradesh&district=Gautam%20Buddha%20Nagar')), [ward]);
  assert.equal((await search('?state=Uttar%20Pradesh&district=Kannur').json()).total, 0);
});
