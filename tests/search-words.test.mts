import test from 'node:test';
import assert from 'node:assert/strict';
import { findTender, makeCatalogue, parseQuery } from '../lib/search.ts';
import { makeSynonyms, synonymGroups } from '../lib/synonyms.ts';

// L11.09: a query word matches whole words and portal synonyms, not pieces of other words.
const base = findTender('bsbccl-nit04-2026')!;
type Row = [id: string, title: string, extra?: { reference?: string; district?: string; lot?: string }];
function catalogue(rows: Row[]) {
  return makeCatalogue(rows.map(([id, title, extra]) => ({ ...base, id, title, buyer: 'Test Works Department', category: 'Works',
    reference: extra?.reference ?? 'REF-' + id, aliases: [], issued: '2026-05-01',
    lots: [{ ...base.lots[0], id: 'L', title: extra?.lot ?? 'Work', evidence: [], notes: [], aliases: [], state: 'Bihar',
      district: extra?.district ?? 'Patna' }] })), '2026-12-12');
}
const ask = (c: ReturnType<typeof catalogue>, q: string) =>
  c.search(parseQuery(new URLSearchParams({ q })), true).items.map(t => t.id);

test('a word starts a word, never the middle of one', () => {
  const c = catalogue([['a', 'Chinchali culvert'], ['b', 'Nali cleaning'], ['c', 'Nalis of ward'], ['d', 'Naliyon ki safai'], ['e', 'Roads of town'], ['f', 'Building plan']]);
  assert.deepEqual(ask(c, 'nali').sort(), ['b', 'c', 'd']);
  assert.deepEqual(ask(c, 'road'), ['e']);
  assert.deepEqual(ask(c, 'build'), ['f']);
  assert.deepEqual(ask(c, 'chinchali'), ['a']);
  assert.deepEqual(ask(c, 'chali'), []);
});

test('a word with a digit still matches as a substring', () => {
  const c = catalogue([['a', 'Works', { reference: 'NIT-12/2026' }], ['b', 'Works', { reference: 'NIT-99/2026' }], ['c', 'Ward 112 lane']]);
  assert.deepEqual(ask(c, '12').sort(), ['a', 'c']);
  assert.deepEqual(ask(c, 'nit 12 2026'), ['a']);
});

// Each group: one query finds a title written with another member, in both directions.
const pairs: [string, string, string][] = [
  ['सड़क', 'PCC road', 'road'], ['road', 'सड़क निर्माण', 'सड़क'], ['sadak', 'PCC road', 'road'], ['road', 'Sarak marammat', 'sarak'],
  ['drain', 'R.C.C. nali ka nirman', 'nali'], ['nala', 'Drainage works', 'drainage'], ['नाली', 'Open drain', 'drain'], ['nullah', 'Nala safai', 'nala'],
  ['pul', 'Bridge repair', 'bridge'], ['bridge', 'Puliya nirman', 'puliya'], ['पुलिया', 'Bridge', 'bridge'], ['bridge', 'पुल निर्माण', 'पुल'],
  ['building', 'Panchayat Bhawan', 'bhavan'], ['भवन', 'School building', 'building'], ['imarat', 'Building', 'building'],
  ['school', 'Vidyalaya boundary', 'vidyalaya'], ['विद्यालय', 'Primary school', 'school'], ['स्कूल', 'School', 'school'],
  ['pond', 'Talab saundarikaran', 'talab'], ['तालाब', 'Pond renovation', 'pond'], ['pokhar', 'Pond', 'pond'],
  ['well', 'Kuan nirman', 'kuan'], ['कुआं', 'Well cover', 'well'], ['kuwa', 'Well', 'well'],
  ['hand pump', 'Handpump repair', 'handpump'], ['handpump', 'Hand pump install', 'hand pump'], ['चापाकल', 'Hand pump', 'hand pump'], ['hand pump', 'Chapakal lagana', 'chapakal'],
  ['water', 'Jal supply', 'jal'], ['jal', 'Water tank', 'water'], ['pani', 'Water', 'water'], ['पानी', 'Water pipe', 'water'], ['जल', 'Water', 'water'],
  ['repair', 'Marammat of hall', 'marammat'], ['मरम्मत', 'Repairing hall', 'repairing'], ['repairs', 'Repair hall', 'repair'],
  ['construction', 'Nirman of hall', 'nirman'], ['निर्माण', 'Construction of hall', 'construction'],
  ['hospital', 'Aspatal bhavan', 'aspatal'], ['अस्पताल', 'Hospital', 'hospital'],
  ['electricity', 'Bijli line', 'bijli'], ['बिजली', 'Electrical wiring', 'electrical'], ['electric', 'Electricity pole', 'electricity'],
  ['toilet', 'Shauchalay nirman', 'shauchalay'], ['शौचालय', 'Toilet block', 'toilet'],
  ['boundary wall', 'Chahardiwari work', 'chahardiwari'], ['चहारदीवारी', 'Boundary wall', 'boundary wall'], ['compound wall', 'Chahardiwari', 'chahardiwari'],
];
test('every synonym group finds titles written with another member', () => {
  for (const [query, title, why] of pairs) {
    const c = catalogue([['hit', title], ['miss', 'Tailoring uniforms']]);
    assert.deepEqual(ask(c, query), ['hit'], `"${query}" should find "${title}" (${why})`);
  }
});

test('the table covers the groups asked for and no word is in two groups', () => {
  assert.equal(synonymGroups.length, 15);
  const folded = makeSynonyms(t => t.normalize('NFKC').toLowerCase()).groups;
  assert.equal(new Set(folded.flat()).size, folded.flat().length);
});

test('two words are ANDed across groups', () => {
  const c = catalogue([['a', 'Nala cleaning', { district: 'Muzaffarpur' }], ['b', 'Nala cleaning', { district: 'Patna' }], ['c', 'Road work', { district: 'Muzaffarpur' }]]);
  assert.deepEqual(ask(c, 'drain muzaffarpur'), ['a']);
  assert.deepEqual(ask(c, 'सड़क muzaffarpur'), ['c']);
  assert.deepEqual(ask(c, 'drain road muzaffarpur'), []);
});

test('a typed word outranks the same meaning written another way', () => {
  // On a tie the later id would sort last, so the synonym row is given the earlier id to expose any tie.
  const c = catalogue([['a-synonym', 'R.C.C. nali ka nirman'], ['z-literal', 'Drain cleaning'], ['m-literal-in-lot', 'Works', { lot: 'Drain cover' }]]);
  const order = ask(c, 'drain');
  assert.equal(order.at(-1), 'a-synonym');
  assert.equal(order.length, 3);
  assert.deepEqual(ask(c, 'nali')[0], 'a-synonym');
});

test('false friends are not matched', () => {
  const c = catalogue([['pulse', 'Pulse oximeter'], ['popular', 'Popular school furniture'], ['jalandhar', 'Jalandhar office'], ['pathology', 'Pathology lab'],
    ['wellness', 'Wellness centre'], ['nalanda', 'Nalanda library'], ['panipat', 'Panipat depot'], ['police', 'पुलिस station'], ['pondicherry', 'Pondicherry stay'],
    ['margin', 'Margin money'], ['chinchali', 'Chinchali culvert'], ['pulley', 'Pulley block']]);
  // Words that are synonyms of something must not appear inside longer, unrelated words.
  for (const q of ['pul', 'पुल', 'jal', 'pani', 'well', 'nala', 'nali', 'pond', 'marg', 'bridge', 'drain', 'water', 'nalini']) {
    assert.deepEqual(ask(c, q), [], q);
  }
  // Unrelated whole-word queries still find their own word, and start-of-word still works for plain words.
  assert.deepEqual(ask(c, 'pulse'), ['pulse']);
  assert.deepEqual(ask(c, 'wellness'), ['wellness']);
  assert.deepEqual(ask(c, 'pathology'), ['pathology']);
  assert.deepEqual(ask(c, 'path'), ['pathology'], 'path is not a synonym: it is only a word start');
  assert.deepEqual(ask(c, 'nalanda'), ['nalanda']);
  assert.deepEqual(ask(catalogue([['r', 'Chandigarh roadster']]), 'road'), ['r'], 'road* is a word start, so roadster is a known, accepted match');
});

test('a synonym never reaches a place name through the district filter words', () => {
  const c = catalogue([['a', 'Office repair', { district: 'Jalandhar' }]]);
  assert.deepEqual(ask(c, 'jal'), []);
  assert.deepEqual(ask(c, 'jalandhar'), ['a']);
  assert.deepEqual(ask(c, 'water'), []);
});

test('the ka ki ke stop words still drop out of a long query', () => {
  const c = catalogue([['a', 'Nali nirman', { district: 'Gaya' }]]);
  assert.deepEqual(ask(c, 'gaya nali ka nirman'), ['a']);
});
