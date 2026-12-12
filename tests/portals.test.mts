import assert from 'node:assert/strict';
import test from 'node:test';
import directory from '../public/portals.json' with { type: 'json' };
import geography from '../geo/data/directory.json' with { type: 'json' };

const { entries } = directory;

test('the published directory contains only dated public link metadata', () => {
  assert.deepEqual(Object.keys(directory).sort(), ['asOf', 'entries']);
  assert.equal(new Date(directory.asOf).toISOString().slice(0, 10), directory.asOf);
  assert.equal(new Set(entries.map(row => row.id)).size, entries.length);
  assert.equal(new Set(entries.map(row => new URL(row.url).href)).size, entries.length);
  for (const entry of entries) {
    assert.deepEqual(Object.keys(entry).sort(), ['area', 'evidence', 'id', 'kind', 'name', 'tags', 'url']);
    assert.match(entry.id, /^[a-z0-9]+(?:-[a-z0-9]+)*$/);
    assert.ok(entry.name.trim());
    assert.ok(entry.tags.length && entry.tags.every(tag => tag.trim()));
    assert.equal(entry.tags.length, new Set(entry.tags).size);
  }
});

test('issuer and citation URLs are HTTPS with reviewed domains and public navigation parameters', () => {
  const otherHosts = new Set([
    'cris.org.in', 'eprocurebel.co.in', 'eprocurebhel.co.in', 'eprocuregrse.co.in',
    'sbi.bank.in', 'tender.nprocure.com', 'www.aai.aero', 'www.kmcgov.in',
    'www.ranchimunicipal.com', 'www.seci.co.in',
  ]);
  const navigation = new Set([
    'https://cris.org.in/loadpage?page=proEPS',
    'https://eprocure.andamannicobar.gov.in/nicgep/app?page=Home&service=page',
    'https://mcludhiana.punjab.gov.in/Home/Tenders?lng=en&mcid=1010',
    'https://www.pmgsytenders.gov.in/nicgep/app?page=FrontEndParticipatingSites&service=page',
  ]);
  for (const row of entries) {
    for (const link of [row.url, row.evidence]) {
      const target = new URL(link);
      assert.equal(target.protocol, 'https:', row.id);
      assert.equal(target.username + target.password + target.port + target.hash, '', row.id);
      assert.ok(/\.(gov|nic)\.in$/.test(target.hostname) || otherHosts.has(target.hostname), row.id);
      if (target.search) assert.ok(navigation.has(link), row.id);
    }
  }
  const operator = entries.find(row => row.id === 'state-gj')!;
  assert.equal(new URL(operator.evidence).hostname, 'gbrc.gujarat.gov.in');
});

test('every state and union territory has a corresponding portal independent of schemes or local boards', () => {
  const areas = new Set(['India']);
  for (const [kind, code, count] of [['State', 'state', 28], ['Union territory', 'ut', 8]] as const) {
    const labels = geography.regions.filter(r => r.kind === code).map(r => r.label);
    assert.equal(labels.length, count);
    assert.deepEqual(new Set(entries.filter(row => row.kind === kind).map(row => row.area)), new Set(labels));
    for (const label of labels) areas.add(label);
  }
  for (const entry of entries) assert.ok(areas.has(entry.area), entry.id);
});

test('shared hosts, alternative deployments and archives retain distinct identities', () => {
  const portals = new Map(entries.map(row => [row.url, row]));
  assert.match(portals.get('https://eprocure.gov.in/eprocure/app')!.name, /eProcure/);
  assert.match(portals.get('https://eprocure.gov.in/epublish/app')!.name, /ePublishing/);
  assert.ok(portals.has('https://etenders.gov.in/eprocure/app'));
  for (const url of ['https://wbtenders.gov.in', 'https://tenders.wb.gov.in/nicgep/app']) {
    assert.equal(portals.get(url)?.area, 'West Bengal');
  }
  for (const route of ['notice_category', 'past-notices']) {
    assert.equal(portals.get(`https://darbhanga.nic.in/${route}/tenders/`)?.kind, 'District');
  }
  const sectors = new Set(entries.filter(row => row.area === 'India').flatMap(row => row.tags));
  for (const tag of ['Defence', 'Railways', 'Infrastructure', 'Coal', 'Mining']) assert.ok(sectors.has(tag));
});
