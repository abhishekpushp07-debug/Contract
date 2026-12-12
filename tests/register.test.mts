import { test } from 'node:test';
import assert from 'node:assert/strict';
import { GET } from '../app/api/v1/coverage/register/route.ts';
import { checkPublication, register, reviewedRegister } from '../lib/register.ts';
import { parseRegisterQuery, registerPath, selectRegister, type Register } from '../lib/register-query.ts';
import { findTender } from '../lib/search.ts';
import published from '../register/data/public.json' with { type: 'json' };

const get = (path = '', etag = '') => GET(new Request('https://example.invalid/api/v1/coverage/register' + path,
  { headers: { 'If-None-Match': etag } }));
const read = async (path = ''): Promise<Register> => (await get(path).json());

test('register export matches the publication and every example resolves to the cited public record', async () => {
  const response = get();
  assert.deepEqual(await response.json(), published);
  assert.equal(get('', response.headers.get('ETag')!).status, 304);
  assert.equal(get('?state=Bihar', response.headers.get('ETag')!).status, 200);
  assert.deepEqual([register.sourceCount, register.buyerCount, register.authorityCount, register.recordCount],
    [8, 10, null, 18]);
  assert.equal(register.regions.length, 36);
  for (const row of register.rows) {
    assert.equal(row.freshness, 'unmeasured');
    assert.equal(row.audit, null);
    for (const {id, reference, checked} of row.records) {
      const item = findTender(id)!;
      assert.equal(item.reference, reference);
      assert.equal(item.checked, checked);
      assert.equal(item.buyer, row.buyer);
      if (row.official) assert.equal(item.source, row.official);
    }
  }
});

test('jurisdiction and office intersect on one row without converting shared portals into more sources', async () => {
  const shared = await read('?state=meghalaya');
  assert.equal(shared.sourceCount, 1);
  assert.equal(shared.buyerCount, 3);
  assert.equal(shared.recordCount, 3);
  assert.equal(shared.regions.length, 1);
  for (const { buyer, buyerId, state } of register.rows) {
    for (const value of [buyer, buyerId]) {
      const url = new URL(registerPath({ state, buyer: value, revision: register.revision }, true), 'https://example.invalid');
      assert.equal(url.pathname, '/api/v1/coverage/register');
      const result = await read(url.search);
      assert.equal(result.asOf, register.asOf);
      assert.equal(result.revision, register.revision);
      assert.deepEqual(result.regions, []);
      assert.deepEqual(result.rows, register.rows.filter(row => row.buyerId === buyerId && row.state === state));
      assert.deepEqual(result, selectRegister(register, parseRegisterQuery(register, url.searchParams)));
    }
  }
  const empty = await read('?state=Ladakh');
  assert.equal(empty.authorityCount, null);
  assert.deepEqual(empty.regions, [{ kind: 'ut', state: 'Ladakh', status: 'empty', sourceCount: 0 }]);
  for (const q of ['?state=Bihar&buyer=meghalaya-pwd', '?buyer=meghalaya', '?state=unverified']) {
    assert.deepEqual((await read(q)).rows, []);
  }
});

test('a failed listing preserves both clocks, the listing-wide total and only the public office example', async () => {
  const result = await read('?buyer=dumka-education');
  assert.equal(result.recordCount, 1);
  const [row] = result.rows;
  assert.equal(row.checkScope, 'listing');
  assert.equal(row.retainedCount, 7);
  assert.equal(row.result, 'failed');
  assert.equal(row.httpStatus, 503);
  assert.equal(row.lastAttempt, '2026-12-11T21:04:10+00:00');
  assert.equal(row.lastSuccess, row.records[0].checked);
  assert.ok(Date.parse(row.lastAttempt!) > Date.parse(row.lastSuccess!));
  assert.equal(row.records[0].id, 'dumka-classrooms-10');
});

test('unknown revisions and malformed links never fall back to every source', async () => {
  assert.equal(get('?revision=missing').status, 404);
  assert.equal(get('?revision=').status, 404);
  for (const query of ['?state=A&state=B', '?buyer=%00', '?buyer=' + 'a'.repeat(257),
    '?operator=1', '?__proto__=1', '?revision=r1&revision=r1']) {
    const response = get(query);
    assert.equal(response.status, 400);
    assert.equal(response.headers.get('Cache-Control'), 'no-store');
  }
});

test('unverified links, changed references and extra operator fields stop publication', () => {
  for (const patch of [
    {official: 'javascript:void(0)'}, {official: 'https://example.invalid/'}, {buyer: 'Another office'},
    {state: 'Unverified'}, {contact: 'private@example.invalid'}, {checkScope: 'sample', retainedCount: 8},
  ]) {
    const snapshot = structuredClone(register);
    Object.assign(snapshot.rows[0], patch);
    assert.throws(() => checkPublication(snapshot));
  }
  const extra = structuredClone(register);
  Object.assign(extra.rows[0].records[0], {contact: 'private@example.invalid'});
  assert.throws(() => checkPublication(extra));
});

const audit = {
  auditRole: 'notices', sampled: '2026-12-11T18:30:00Z', from: '2026-12-01T00:00:00+05:30',
  to: '2026-12-12T00:00:00+05:30', matched: 18, total: 20,
  accessible: 7, sourceLagMinutes: 10, amendmentLagMinutes: 45,
} as const;

function candidate(patch: object): Register {
  const snapshot = structuredClone(register);
  Object.assign(snapshot.rows[0], patch);
  return snapshot;
}

test('each measurement has a status, positive denominator, ordered window and typed metrics', () => {
  for (const freshness of ['current', 'stale']) {
    const measured = candidate({ freshness, audit, gaps: ['Unmatched reference invitations (2)'] });
    assert.deepEqual(checkPublication(measured).rows[0].audit, audit);
    assert.throws(() => checkPublication(candidate({ freshness, audit: null })), /audit status/);
  }
  assert.throws(() => checkPublication(candidate({ audit })), /audit status/);
  assert.throws(() => checkPublication(candidate({ freshness: 'current', audit, roles: ['awards'] })));
  for (const patch of [
    { matched: 21 }, { matched: -1 }, { matched: '1' }, { matched: 0, total: 0 }, { total: 20.5 },
    { total: true }, { accessible: -1 }, { accessible: '7' }, { sourceLagMinutes: -1 },
    { amendmentLagMinutes: Infinity }, { sourceLagMinutes: '10' }, { auditRole: 'awards' },
    { sampled: '2026-12-11T18:29:59.999999Z' }, { sampled: '2026-12-12T00:00:00.000001Z' },
    { to: audit.from }, { from: '2026-11-31T00:00:00Z' }, { from: '2026-12-01T00:00:00' },
  ]) {
    const snapshot = candidate({ freshness: 'current', audit: { ...audit, ...patch } });
    assert.throws(() => checkPublication(snapshot), /audit|timestamp/);
  }
});

test('operator details cannot enter the export through nested values, labels or new fields', () => {
  const operator = { contact: 'private@example.invalid' };
  for (const patch of [
    { roles: ['notices', operator] }, { gaps: [operator] }, { gaps: [operator.contact] },
    { source: operator }, { source: 'https://example.invalid/' }, { lastAttempt: operator },
    { freshness: 'current', audit: { ...audit, accessible: operator } },
    { freshness: 'current', audit: { ...audit, ...operator } },
  ]) {
    const snapshot = candidate(patch);
    assert.throws(() => checkPublication(snapshot));
    assert.throws(() => reviewedRegister(snapshot));
  }
  assert.throws(() => checkPublication({ ...register, ...operator }));
});

test('the production register rejects even well-formed changes outside the reviewed revision', () => {
  assert.deepEqual(reviewedRegister(register), register); // Property order differs from the input JSON.
  for (const altered of [
    { ...register, asOf: '2026-12-13T00:00:00Z' },
    candidate({ source: 'Changed name' }),
    candidate({ freshness: 'current', audit, gaps: ['Unmatched reference invitations (2)'] }),
  ]) {
    assert.doesNotThrow(() => checkPublication(altered));
    assert.throws(() => reviewedRegister(altered), /Unreviewed register publication/);
  }
});
