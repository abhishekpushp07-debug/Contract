import test, { type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import { createHash } from 'node:crypto';
import { mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Tender } from '../lib/catalogue.ts';
import { current, findTender, live, liveEditions, QueryError, revision, search } from '../lib/search.ts';
import { problem, reply } from '../lib/response.ts';
import { GET } from '../app/api/v1/tenders/route.ts';

const sample = readFileSync('data/sample.json');
const sha256 = (bytes: Buffer | string) => createHash('sha256').update(bytes).digest('hex');
const archive = { ...current(), edition: { digest: sha256(sample), source: 'archive' as const, refreshFailed: false } };
const records: Tender[] = JSON.parse(sample.toString('utf8'));
const marked = JSON.stringify(records.map(t => t.id === 'bsbccl-nit04-2026' ? { ...t, title: t.title + ' Quillwort' } : t));

// A fresh editions directory outside the repository, with an injected clock.
function editions(t: TestContext) {
  const dir = mkdtempSync(join(tmpdir(), 'contract-editions-'));
  t.after(() => rmSync(dir, { recursive: true, force: true }));
  const log = t.mock.method(console, 'error', () => {});
  let time = 0;
  return { dir, log, current: liveEditions(dir, archive, () => time), later: () => { time += 30_000; } };
}

function publish(dir: string, name: string, body: Buffer | string, manifest: object = {}) {
  writeFileSync(join(dir, name), body);
  writeFileSync(join(dir, 'current.json'), JSON.stringify({
    edition: sha256(body), file: name, generated_at: '2026-12-14T06:00:00Z',
    count: JSON.parse(body.toString()).length, ...manifest,
  }));
}

test('without a valid edition the bundled sample is served and labelled as the archive', t => {
  const { current, log } = editions(t);
  const served = current();
  assert.deepEqual(served.edition, { digest: sha256(sample), source: 'archive', refreshFailed: true });
  assert.equal(served.revision, revision);
  assert.equal(served.search({}).total, records.length);
  for (const dir of [undefined, 'data', join(process.cwd(), 'data'), process.cwd()]) {
    const fallback = liveEditions(dir, archive, () => 0)();
    assert.equal(fallback.edition?.source, 'archive');
    assert.equal(fallback.edition?.refreshFailed, true);
  }
  assert.match(String(log.mock.calls.at(-1)?.arguments[0]), /absolute path outside the repository/);
  // The ignored editions folder is accepted. This one has no manifest yet.
  liveEditions(join(process.cwd(), 'editions', 'missing'), archive, () => 0)();
  assert.match(String(log.mock.calls.at(-1)?.arguments[0]), /ENOENT/);
});

test('an edition swap is picked up without a rebuild and changes the revision', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'a.json', sample);
  const a = current();
  assert.deepEqual(a.edition, { digest: sha256(sample), source: 'live', refreshFailed: false });
  assert.equal(a.revision, revision);
  publish(dir, 'b.json', marked);
  // The manifest is read at most once per interval.
  assert.equal(current(), a);
  later();
  const b = current();
  assert.equal(b.edition?.digest, sha256(marked));
  assert.equal(b.edition?.source, 'live');
  assert.notEqual(b.revision, a.revision);
  assert.equal(a.search({q: 'Quillwort'}).total, 0);
  assert.deepEqual(b.search({q: 'Quillwort'}).items.map(item => item.id), ['bsbccl-nit04-2026']);
  // The same digest under a new manifest reuses the loaded catalogue.
  publish(dir, 'b-copy.json', marked, { generated_at: '2026-12-14T07:00:00Z' });
  later();
  assert.equal(current(), b);
  publish(dir, 'b-copy.json', marked, { count: records.length + 1 });
  later();
  assert.equal(current().search, b.search);
  assert.equal(current().edition?.refreshFailed, true);
});

test('a manifest that does not match its edition keeps the last good edition', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'a.json', sample);
  const a = current();
  for (const manifest of [
    { edition: sha256('another file') }, { count: records.length - 1 }, { file: '../b.json' },
    { file: 'current.json' }, { generated_at: '14 December 2026' }, { count: '18' }, { note: 'extra' },
  ]) {
    publish(dir, 'b.json', marked, manifest);
    later();
    const kept = current();
    assert.equal(kept.search, a.search, JSON.stringify(manifest));
    assert.deepEqual(kept.edition, { ...a.edition, refreshFailed: true });
    assert.equal(kept.search({q: 'Quillwort'}).total, 0);
  }
  publish(dir, 'b.json', marked);
  later();
  assert.deepEqual(current().edition, { digest: sha256(marked), source: 'live', refreshFailed: false });
});

test('an invalid record keeps the last good edition', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'a.json', sample);
  const a = current();
  const withdrawn = records.find(r => r.id === 'bsbccl-nit82-2025')!;
  const conflicting = { ...withdrawn, lots: [{ ...withdrawn.lots[0], deadline: '2026-06-10T15:00' }] };
  for (const invalid of [
    records.map(r => r === withdrawn ? conflicting : r),
    [...records, records[0]],
    records.map(r => ({ ...r, checked: undefined })),
  ]) {
    publish(dir, 'b.json', JSON.stringify(invalid));
    later();
    assert.equal(current().search, a.search);
    assert.equal(current().edition?.refreshFailed, true);
  }
});

test('a cursor from an earlier edition is refused after a swap', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'a.json', sample);
  const a = current();
  const cursor = a.search({}).next!;
  assert.equal(a.search({cursor}).items.length > 0, true);
  publish(dir, 'b.json', marked);
  later();
  assert.throws(() => current().search({cursor}), (error: Error) => error instanceof QueryError &&
    error.message === 'This page belongs to a different search or snapshot. Start at the first page.');
});

test('sample mode keeps one pinned catalogue and unchanged responses', async () => {
  assert.equal(live, false);
  assert.equal(current(), current());
  assert.equal(current().edition, undefined);
  assert.equal(current().search, search);
  assert.equal(current().findTender, findTender);
  const response = GET(new Request('http://localhost/api/v1/tenders?state=Bihar'));
  assert.deepEqual([...response.headers.keys()], ['cache-control', 'content-type', 'etag']);
  assert.deepEqual(await response.json(), JSON.parse(JSON.stringify(search({state: 'Bihar'}))));
  const failed = GET(new Request('http://localhost/api/v1/tenders?cursor=12.stale'));
  assert.equal(failed.status, 400);
  assert.deepEqual([...failed.headers.keys()], ['cache-control', 'content-type']);
  const request = new Request('http://localhost/api/v1/tenders');
  assert.deepEqual([...reply(request, {}).headers.keys()], ['cache-control', 'content-type', 'etag']);
  assert.deepEqual([...problem(404, 'x').headers.keys()], ['cache-control', 'content-type']);
});

test('the bundled archive stays pinned to its build in sample and live modes', () => {
  for (const mode of ['', 'live']) {
    for (const [snapshot, ok] of [[sha256(sample), true], [sha256('changed'), false]] as const) {
      const run = spawnSync(process.execPath, ['--experimental-strip-types', '--input-type=module', '-e',
        "await import('./lib/search.ts')"], {
        encoding: 'utf8', env: { ...process.env, CONTRACT_ARCHIVE: mode, CONTRACT_SNAPSHOT: snapshot },
      });
      assert.equal(run.status === 0, ok, mode + ' ' + run.stderr);
      if (!ok) assert.match(run.stderr, /Archive changed since compilation/);
    }
  }
});
