import test, { type TestContext } from 'node:test';
import assert from 'node:assert/strict';
import { spawnSync } from 'node:child_process';
import crypto, { createHash } from 'node:crypto';
import fs, { mkdirSync, mkdtempSync, readFileSync, rmSync, utimesSync, writeFileSync } from 'node:fs';
import { syncBuiltinESMExports } from 'node:module';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import type { Lot, Tender } from '../lib/catalogue.ts';
import { current, findTender, live, liveEditions, QueryError, revision, search } from '../lib/search.ts';
import { problem, reply } from '../lib/response.ts';
import { GET } from '../app/api/v1/tenders/route.ts';

const sample = readFileSync('data/sample.json');
const sha256 = (bytes: Buffer | string) => createHash('sha256').update(bytes).digest('hex');
const archive = { ...current(), edition: { digest: sha256(sample), source: 'archive' as const, refreshFailed: false } };
const records: Tender[] = JSON.parse(sample.toString('utf8'));
// A live lot is served only until an IST deadline. Give every sample lot one and leave out the
// withdrawn and cancelled tenders, so the whole edition is served at the test clock's time 0.
const dated: Tender[] = records.filter(t => t.lots.every(lot => !lot.status)).map(t => ({ ...t,
  lots: t.lots.map(lot => ({ ...lot, timeZone: 'IST' as const, deadline: lot.deadline ?? '2027-01-29T17:00' })) }));
const opened = JSON.stringify(dated);
const marked = JSON.stringify(dated.map(t => t.id === 'bsbccl-nit04-2026' ? { ...t, title: t.title + ' Quillwort' } : t));

// A fresh editions directory outside the repository, with an injected clock.
// Its parent is private to the test, so files beside the directory stay contained.
function editions(t: TestContext) {
  const root = mkdtempSync(join(tmpdir(), 'contract-editions-'));
  const dir = join(root, 'editions');
  mkdirSync(dir);
  t.after(() => rmSync(root, { recursive: true, force: true }));
  const log = t.mock.method(console, 'error', () => {});
  let time = 0;
  return { root, dir, log, current: liveEditions(dir, archive, () => time),
    later: () => { time += 30_000; }, rewind: () => { time -= 60_000; } };
}

// Point the manifest at a file, with the digest and count of the given body.
function point(dir: string, file: string, body: Buffer | string, manifest: object = {}) {
  writeFileSync(join(dir, 'current.json'), JSON.stringify({
    edition: sha256(body), file, generated_at: '2026-12-14T06:00:00Z',
    count: JSON.parse(body.toString()).length, ...manifest,
  }));
}

function publish(dir: string, name: string, body: Buffer | string, manifest: object = {}) {
  writeFileSync(join(dir, name), body);
  point(dir, name, body, manifest);
}

const lastLog = (log: ReturnType<typeof editions>['log']) => String(log.mock.calls.at(-1)?.arguments[0]);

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
  assert.equal(lastLog(log), 'Live edition refresh failed: directory-not-allowed');
  // The ignored editions folder is accepted. This one has no manifest yet.
  liveEditions(join(process.cwd(), 'editions', 'missing'), archive, () => 0)();
  assert.equal(lastLog(log), 'Live edition refresh failed: manifest-unreadable (Error ENOENT)');
});

test('an edition swap is picked up without a rebuild and changes the revision', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'a.json', opened);
  const a = current();
  assert.deepEqual(a.edition, { digest: sha256(opened), source: 'live', refreshFailed: false, generatedAt: '2026-12-14T06:00:00Z' });
  assert.equal(a.search({}).total, dated.length);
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
  assert.equal(current().search, b.search);
  assert.equal(current().edition?.generatedAt, '2026-12-14T07:00:00Z');
  publish(dir, 'b-copy.json', marked, { count: dated.length + 1 });
  later();
  assert.equal(current().search, b.search);
  assert.equal(current().edition?.refreshFailed, true);
});

test('a manifest that does not match its edition keeps the last good edition', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'a.json', opened);
  const a = current();
  for (const manifest of [
    { edition: sha256('another file') }, { count: dated.length - 1 }, { file: '../b.json' },
    { file: 'current.json' }, { generated_at: '14 December 2026' }, { count: '18' }, { note: 'extra' },
    { stale_after: '2026-12-21' }, { stale_after: null },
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
  assert.deepEqual(current().edition, { digest: sha256(marked), source: 'live', refreshFailed: false, generatedAt: '2026-12-14T06:00:00Z' });
});

test('an invalid record keeps the last good edition', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'a.json', opened);
  const a = current();
  const withdrawn = records.find(r => r.id === 'bsbccl-nit82-2025')!;
  const conflicting = { ...withdrawn, lots: [{ ...withdrawn.lots[0], deadline: '2026-06-10T15:00' }] };
  for (const invalid of [
    [...dated, conflicting],
    [...dated, dated[0]],
    dated.map(r => ({ ...r, checked: undefined })),
  ]) {
    publish(dir, 'b.json', JSON.stringify(invalid));
    later();
    assert.equal(current().search, a.search);
    assert.equal(current().edition?.refreshFailed, true);
  }
});

test('from its stale_after on an edition lists nothing, and an empty edition loads', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'b.json', marked, { stale_after: '1970-01-01T00:01:00Z' });
  const b = current();
  assert.equal(b.search({q: 'Quillwort'}).total, 1);
  later();
  later();  // 60 s: the stale_after instant itself
  const withheld = current();
  assert.deepEqual(withheld.edition, { ...b.edition, stale: true });
  assert.deepEqual([withheld.search({}).total, withheld.search({q: 'Quillwort'}).total], [0, 0]);
  // A later stale_after for the same edition serves the loaded catalogue again.
  publish(dir, 'b.json', marked, { stale_after: '1970-01-01T00:10:00Z' });
  later();
  assert.equal(current().search, b.search);
  assert.deepEqual(current().edition, { digest: sha256(marked), source: 'live', refreshFailed: false, generatedAt: '2026-12-14T06:00:00Z', staleAfter: 600_000 });
  publish(dir, 'empty.json', '[]');
  later();
  assert.deepEqual(current().edition, { digest: sha256('[]'), source: 'live', refreshFailed: false, generatedAt: '2026-12-14T06:00:00Z' });
  assert.equal(current().search({}).total, 0);
});

test('a lot without an IST deadline and time is never served live', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'raw.json', sample);  // no sample lot names its time zone
  assert.deepEqual([current().search({}).total, current().edition], [0, { digest: sha256(sample), source: 'live', refreshFailed: false, generatedAt: '2026-12-14T06:00:00Z' }]);
  const [first, second] = dated.find(t => t.id === 'bsbccl-nit04-2026')!.lots;
  const cases: [Lot[], string[] | undefined][] = [
    [[{ ...first, timeZone: undefined }, second], ['02']],
    [[first, { ...second, deadline: '2026-06-22' }], ['01']],
    [[{ ...first, timeZone: undefined }, { ...second, deadline: '2026-06-22' }], undefined],
  ];
  for (const [lots, kept] of cases) {
    publish(dir, 'b.json', JSON.stringify(dated.map(t => t.id === 'bsbccl-nit04-2026' ? { ...t, lots } : t)));
    later();
    assert.equal(current().edition?.refreshFailed, false);
    assert.deepEqual(current().findTender('bsbccl-nit04-2026')?.lots.map(lot => lot.id), kept);
    assert.equal(current().search({}).total, kept ? dated.length : dated.length - 1);
  }
});

test('a lot leaves at its IST deadline, and only a closing rebuilds the catalogue', t => {
  const { dir } = editions(t);
  // bsbccl-nit04-2026 has lot 01 closing at 15:00 IST on 10 June 2026 and lot 02 on 22 June.
  const first = Date.parse('2026-06-10T15:00:00+05:30'), second = Date.parse('2026-06-22T15:00:00+05:30');
  let time = first - 60_000;
  const current = liveEditions(dir, archive, () => time);
  publish(dir, 'a.json', opened);
  const open = current();
  const cursor = open.search({}).next!;
  // Two tenders closed in 2023 and 2025. Every catalogue build hashes its revision, so the hash
  // count is a spy on rebuilds. A refresh of an unchanged manifest hashes nothing.
  assert.deepEqual([open.search({}).total, open.findTender('bsbccl-nit04-2026')?.lots.map(lot => lot.id)], [dated.length - 2, ['01', '02']]);
  const hash = t.mock.method(crypto, 'createHash');
  syncBuiltinESMExports();
  try {
    const at = (instant: number) => { time = instant; return current(); };
    for (const instant of [first - 30_001, first - 1]) assert.equal(at(instant), open);
    assert.equal(hash.mock.callCount(), 0);
    const closed = at(first);
    const builds = hash.mock.callCount();
    assert.equal(builds > 0, true);
    assert.deepEqual([closed.search({}).total, closed.findTender('bsbccl-nit04-2026')?.lots.map(lot => lot.id)], [dated.length - 2, ['02']]);
    hash.mock.resetCalls();
    for (const instant of [first + 1, first + 30_000, second - 1]) assert.equal(at(instant), closed);
    assert.equal(hash.mock.callCount(), 0);
    const gone = at(second);
    assert.equal(hash.mock.callCount(), builds);
    assert.deepEqual([gone.search({}).total, gone.findTender('bsbccl-nit04-2026')], [dated.length - 3, undefined]);
  } finally {
    hash.mock.restore();
    syncBuiltinESMExports();
  }
  // A cursor from before a closing is refused, as after an edition swap.
  assert.throws(() => current().search({cursor}), (error: Error) => error instanceof QueryError &&
    error.message === 'This page belongs to a different search or snapshot. Start at the first page.');
});

test('a cursor from an earlier edition is refused after a swap', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'a.json', opened);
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
  assert.deepEqual([...response.headers.keys()], ['access-control-allow-origin', 'access-control-expose-headers', 'cache-control', 'content-type', 'etag']);
  assert.deepEqual(await response.json(), JSON.parse(JSON.stringify(search({state: 'Bihar'}))));
  const failed = GET(new Request('http://localhost/api/v1/tenders?cursor=12.stale'));
  assert.equal(failed.status, 400);
  assert.deepEqual([...failed.headers.keys()], ['access-control-allow-origin', 'cache-control', 'content-type']);
  const request = new Request('http://localhost/api/v1/tenders');
  assert.deepEqual([...reply(request, {}).headers.keys()], ['access-control-allow-origin', 'access-control-expose-headers', 'cache-control', 'content-type', 'etag']);
  assert.deepEqual([...problem(404, 'x').headers.keys()], ['access-control-allow-origin', 'cache-control', 'content-type']);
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

test('the manifest can only name a file inside the editions directory', t => {
  const { root, dir, current, later } = editions(t);
  publish(dir, 'a.json', opened);
  const a = current();
  // Valid editions beside and below the directory would load without the file name check.
  mkdirSync(join(dir, 'sub'));
  writeFileSync(join(root, 'x.json'), marked);
  writeFileSync(join(dir, 'sub', 'x.json'), marked);
  for (const file of ['../x.json', join(root, 'x.json'), 'sub/x.json', 'current.json']) {
    point(dir, file, marked);
    later();
    assert.equal(current().search, a.search, file);
    assert.deepEqual(current().edition, { ...a.edition, refreshFailed: true }, file);
  }
});

test('a clock that moves back still picks up a new edition', t => {
  const { dir, current, later, rewind } = editions(t);
  publish(dir, 'a.json', opened);
  later();
  const a = current();
  publish(dir, 'b.json', marked);
  rewind();
  assert.notEqual(current().search, a.search);
  assert.equal(current().edition?.digest, sha256(marked));
});

test('non-regular and oversized files are refused before they are read', t => {
  const { dir, log, current, later } = editions(t);
  publish(dir, 'a.json', opened);
  const a = current();
  mkdirSync(join(dir, 'x.json'));
  point(dir, 'x.json', marked);
  later();
  assert.equal(current().search, a.search);
  assert.equal(lastLog(log), 'Live edition refresh failed: edition-not-a-file');
  // Valid JSON padded past 128 MiB, and a valid manifest padded past 4 KiB.
  publish(dir, 'big.json', marked + ' '.repeat(128 * 1024 * 1024 + 1 - Buffer.byteLength(marked)));
  later();
  assert.equal(current().search, a.search);
  assert.equal(lastLog(log), 'Live edition refresh failed: edition-too-large');
  publish(dir, 'b.json', marked);
  writeFileSync(join(dir, 'current.json'), readFileSync(join(dir, 'current.json'), 'utf8') + ' '.repeat(4096));
  later();
  assert.equal(current().search, a.search);
  assert.equal(current().edition?.refreshFailed, true);
  assert.equal(lastLog(log), 'Live edition refresh failed: manifest-too-large');
});

test('an edition over the old 64 MiB limit loads (L10.36: the live edition was 73 MB on 16 Dec)', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'a.json', opened);
  later();
  const big = marked + ' '.repeat(64 * 1024 * 1024 + 1 - Buffer.byteLength(marked));
  publish(dir, 'big.json', big);
  later();
  assert.equal(current().edition?.digest, sha256(big));
  assert.equal(current().edition?.refreshFailed, false);
});

test('a refused edition is not read again until its manifest or file changes', t => {
  const { dir, log, current, later } = editions(t);
  publish(dir, 'a.json', opened);
  const a = current();
  // Same size and modification time, different bytes: a digest mismatch.
  const path = join(dir, 'b.json');
  writeFileSync(path, marked.replace('Quillwort', 'Quillworx'));
  utimesSync(path, 1e9, 1e9);
  point(dir, 'b.json', marked);
  later();
  assert.equal(current().edition?.refreshFailed, true);
  // Bytes now match, but the size, time and manifest look unchanged, so the file is not read again.
  writeFileSync(path, marked);
  utimesSync(path, 1e9, 1e9);
  later();
  assert.equal(current().search, a.search);
  assert.equal(current().edition?.refreshFailed, true);
  point(dir, 'b.json', marked, { generated_at: '2026-12-14T07:00:00Z' });
  later();
  assert.deepEqual(current().edition, { digest: sha256(marked), source: 'live', refreshFailed: false, generatedAt: '2026-12-14T07:00:00Z' });
  assert.deepEqual(log.mock.calls.map(call => call.arguments[0]), ['Live edition refresh failed: digest-mismatch']);
});

test('a corrected edition file under the same manifest is retried', t => {
  const { dir, current, later } = editions(t);
  publish(dir, 'a.json', opened);
  current();
  writeFileSync(join(dir, 'b.json'), marked + ' ');
  point(dir, 'b.json', marked);
  later();
  assert.equal(current().edition?.refreshFailed, true);
  writeFileSync(join(dir, 'b.json'), marked);
  later();
  assert.deepEqual(current().edition, { digest: sha256(marked), source: 'live', refreshFailed: false, generatedAt: '2026-12-14T06:00:00Z' });
});

test('an edition file that appears after its manifest is picked up', t => {
  const { dir, log, current, later } = editions(t);
  point(dir, 'a.json', opened);
  assert.deepEqual(current().edition, { ...archive.edition, refreshFailed: true });
  assert.equal(lastLog(log), 'Live edition refresh failed: edition-unreadable (Error ENOENT)');
  later();
  assert.equal(current().edition?.source, 'archive');
  writeFileSync(join(dir, 'a.json'), opened);
  later();
  assert.deepEqual(current().edition, { digest: sha256(opened), source: 'live', refreshFailed: false, generatedAt: '2026-12-14T06:00:00Z' });
});

test('a read error on an unchanged file is retried at the next interval', t => {
  const { dir, log, current, later } = editions(t);
  publish(dir, 'a.json', opened);
  const a = current();
  publish(dir, 'b.json', marked);
  // Fail one read of the edition after its stat succeeds, as EIO or EMFILE would.
  const read = fs.readFileSync;
  let failures = 1;
  const mocked = t.mock.method(fs, 'readFileSync', (...args: Parameters<typeof read>) => {
    if (String(args[0]).endsWith('b.json') && failures-- > 0) throw Object.assign(new Error('simulated'), { code: 'EIO' });
    return read(...args);
  });
  syncBuiltinESMExports();
  try {
    later();
    assert.equal(current().search, a.search);
    assert.equal(lastLog(log), 'Live edition refresh failed: edition-unreadable (Error EIO)');
    later();
    assert.deepEqual(current().edition, { digest: sha256(marked), source: 'live', refreshFailed: false, generatedAt: '2026-12-14T06:00:00Z' });
  } finally {
    mocked.mock.restore();
    syncBuiltinESMExports();
  }
});
