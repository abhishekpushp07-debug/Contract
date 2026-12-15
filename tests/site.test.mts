import test from 'node:test';
import assert from 'node:assert/strict';
import { readSite, site, resetSite, originOf } from '../lib/site.ts';
import { publicOrigin } from '../lib/export.ts';
import { rules } from '../lib/seo.ts';
import { entries, limit } from '../lib/seo.ts';
import { manifest } from '../lib/manifest.ts';
import { search } from '../lib/search.ts';

const names = ['CONTRACT_SITE_NAME', 'CONTRACT_SITE_URL', 'CONTRACT_INDEXABLE'];
// Run with the given settings, then put the environment back.
function using<T>(env: Record<string, string>, run: () => T): T {
  const was = names.map(n => process.env[n]);
  for (const n of names) delete process.env[n];
  Object.assign(process.env, env);
  resetSite();
  try { return run(); } finally {
    names.forEach((n, i) => was[i] === undefined ? delete process.env[n] : (process.env[n] = was[i]));
    resetSite();
  }
}
const req = (url: string, headers: Record<string, string> = {}) => new Request(url, { headers });

test('defaults keep today: name contract, no url, not indexable', () => {
  assert.deepEqual(using({}, site), { name: 'contract', indexable: false });
  assert.deepEqual(readSite({}), { name: 'contract', indexable: false });
});

test('valid settings are read, trimmed and normalised', () => {
  assert.deepEqual(readSite({ CONTRACT_SITE_NAME: '  buildpay  ', CONTRACT_SITE_URL: 'HTTPS://Buildpay.COM/', CONTRACT_INDEXABLE: '1' }),
    { name: 'buildpay', url: 'https://buildpay.com', indexable: true });
  assert.equal(originOf('https://Example.org:8443'), 'https://example.org:8443');
  assert.equal(originOf('http://localhost:3000/'), 'http://localhost:3000');
  assert.equal(originOf('http://127.0.0.1:3000'), 'http://127.0.0.1:3000');
  assert.equal(readSite({ CONTRACT_SITE_NAME: 'x'.repeat(40) }).name, 'x'.repeat(40));
});

test('every invalid setting falls back to its default', () => {
  for (const bad of ['https://a.example/path', 'https://a.example/a/', 'https://a.example?x=1', 'https://a.example/?x=1', 'https://a.example#top',
    'https://user:pw@a.example', 'https://user@a.example', 'http://a.example', 'ftp://a.example', 'a.example', '//a.example', '', '   ', 'https://', 'https://a.example\n/'])
    assert.equal(readSite({ CONTRACT_SITE_URL: bad }).url, undefined, JSON.stringify(bad));
  for (const bad of ['x'.repeat(41), '', '   ', 'bad\u0000name', 'tab\there', 'line\nbreak'])
    assert.equal(readSite({ CONTRACT_SITE_NAME: bad }).name, 'contract', JSON.stringify(bad));
  for (const bad of ['true', 'yes', '0', '', ' 1', '1 ', 'on']) assert.equal(readSite({ CONTRACT_INDEXABLE: bad }).indexable, false, bad);
});

test('settings are read at request time, not frozen', () => {
  assert.equal(using({ CONTRACT_SITE_NAME: 'one' }, () => site().name), 'one');
  assert.equal(using({ CONTRACT_SITE_NAME: 'two' }, () => site().name), 'two');
  using({ CONTRACT_SITE_NAME: 'a' }, () => { process.env.CONTRACT_SITE_NAME = 'b'; assert.equal(site().name, 'b'); });
});

test('the permalink origin: a configured url beats forwarded headers; unset keeps the old behaviour', () => {
  const forwarded = { host: '127.0.0.1:3000', 'x-forwarded-host': 'proxy.example', 'x-forwarded-proto': 'https' };
  assert.equal(using({ CONTRACT_SITE_URL: 'https://Canonical.example/' }, () => publicOrigin(req('http://127.0.0.1:3000/x', forwarded))), 'https://canonical.example');
  assert.equal(using({ CONTRACT_SITE_URL: 'https://canonical.example' }, () => publicOrigin(req('http://localhost:3000/x'))), 'https://canonical.example');
  assert.equal(using({}, () => publicOrigin(req('http://127.0.0.1:3000/x', forwarded))), 'https://proxy.example');
  assert.equal(using({}, () => publicOrigin(req('http://127.0.0.1:3000/x', { host: '127.0.0.1:3000' }))), '', 'loopback stays relative');
  assert.equal(using({ CONTRACT_SITE_URL: 'https://a.example/path' }, () => publicOrigin(req('http://localhost:3000/x'))), '', 'invalid url is unset');
});

test('robots: noindex by default, open with api excluded when indexable, sitemap only with a url', () => {
  assert.deepEqual(using({}, rules), { rules: { userAgent: '*', disallow: '/' } });
  assert.deepEqual(using({ CONTRACT_SITE_URL: 'https://a.example' }, rules), { rules: { userAgent: '*', disallow: '/' } }, 'a url alone does not open the site');
  assert.deepEqual(using({ CONTRACT_INDEXABLE: '1' }, rules), { rules: { userAgent: '*', allow: '/', disallow: '/api/' } });
  assert.deepEqual(using({ CONTRACT_INDEXABLE: '1', CONTRACT_SITE_URL: 'https://A.example/' }, rules),
    { rules: { userAgent: '*', allow: '/', disallow: '/api/' }, sitemap: 'https://a.example/sitemap.xml' });
});

test('sitemap: empty unless indexable and a url is set; absolute home, state and district pages; capped', () => {
  assert.deepEqual(using({}, entries), []);
  assert.deepEqual(using({ CONTRACT_INDEXABLE: '1' }, entries), []);
  assert.deepEqual(using({ CONTRACT_SITE_URL: 'https://a.example' }, entries), []);
  const list = using({ CONTRACT_INDEXABLE: '1', CONTRACT_SITE_URL: 'https://a.example' }, entries);
  assert.equal(list[0].url, 'https://a.example/');
  assert.ok(list.length > 2 && list.every(e => e.url.startsWith('https://a.example/')), 'absolute');
  assert.ok(list.some(e => /^https:\/\/a\.example\/worksites\/[^/]+$/.test(e.url)), 'state pages');
  assert.ok(list.some(e => /\/district\//.test(e.url)), 'district pages');
  assert.ok(list.every(e => !e.url.includes('tender=') && e.lastModified === search({}).asOf), 'no tenders; dated by the edition');
  assert.equal(new Set(list.map(e => e.url)).size, list.length);
  assert.ok(list.length <= limit && limit === 50_000);
});

test('the manifest names the site and its canonical url', () => {
  assert.deepEqual(using({}, () => manifest(search).site), { name: 'contract', url: null });
  assert.deepEqual(using({ CONTRACT_SITE_NAME: 'buildpay', CONTRACT_SITE_URL: 'https://buildpay.com' }, () => manifest(search).site), { name: 'buildpay', url: 'https://buildpay.com' });
});
