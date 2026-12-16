import { filterKeys, matchesLot, matchesNotice, parseFilters, QueryError, readFilters, validDay } from './filters.ts';
import { nationalDepartments } from './national.ts';
import { register } from './register.ts';
import { sourceTraceFor } from './source-trace.ts';
import { enter, has, makeSynonyms, makeVocabulary, newPostings, type Postings, type Term, type Unit } from './synonyms.ts';
import { activeRegions, coverageOf, directory } from './scope.ts';
import { createHash } from 'node:crypto';
import { readFileSync, statSync } from 'node:fs';
import { isAbsolute, join, relative, sep } from 'node:path';
import { buyerNameLimit, type BuyerQuery, type BuyerResults, type Query, type Results,
  type SortOrder, type Tender, type Lot, type WorksiteDistrict } from './catalogue.ts';

const pageSize = 12;
export const sortOrders: readonly SortOrder[] = ['relevance', 'newest', 'oldest', 'deadline', 'time-left', 'value', 'value-low'];
const digest = (text: string) => createHash('sha256').update(text).digest('base64url').slice(0, 20);

export { QueryError };

function parameters(params: URLSearchParams, keys: string[]) {
  for (const key of params.keys()) {
    if (!keys.includes(key) || params.getAll(key).length > 1) {
      throw new QueryError('Unexpected or repeated search parameter');
    }
  }
  return (name: string, limit: number) => {
    const value = params.get(name);
    if (value && (value.trim().length > limit || /[\u0000-\u001f\u007f]/.test(value))) {
      throw new QueryError('Invalid ' + name);
    }
    return value?.trim() || undefined;
  };
}

function parseScope(scope?: string): Query['scope'] {
  if (scope !== undefined && scope !== 'national') throw new QueryError('Invalid issuing authority scope');
  return scope;
}

export function parseBuyerQuery(params: URLSearchParams): BuyerQuery {
  const get = parameters(params, ['q', 'cursor', 'scope', 'state']);
  return { scope: parseScope(get('scope', 12)), q: get('q', buyerNameLimit), state: get('state', 100), cursor: get('cursor', 80) };
}

export function parseQuery(params: URLSearchParams): Query {
  const get = parameters(params, [...filterKeys, 'scope', 'q', 'state', 'city', 'district', 'category', 'buyer', 'amended', 'sort', 'ids', 'cursor']);
  const sort = get('sort', 12) ?? 'relevance';
  if (!sortOrders.includes(sort as SortOrder)) throw new QueryError('Invalid sort');
  const amended = get('amended', 1);
  if (amended && !['0', '1'].includes(amended)) throw new QueryError('Invalid amended flag');
  const ids = params.has('ids') ? (get('ids', 13000)?.split(',') || []) : undefined;
  if (ids && (ids.length > 100 || ids.some(id => !/^[a-zA-Z0-9._-]{1,128}$/.test(id)))) {
    throw new QueryError('Invalid saved selection');
  }
  const city = get('city', 100);
  if (city && !get('state', 100)) throw new QueryError('Choose the worksite state for a city.');
  const filters = parseFilters(readFilters(key => get(key, 32)));
  return { ...filters, ...(city && { city }), scope: parseScope(get('scope', 12)), q: get('q', 160), state: get('state', 100), district: get('district', 100), category: get('category', 100),
    buyer: get('buyer', buyerNameLimit), ids, sort: sort as SortOrder, amended: amended === '1', cursor: get('cursor', 80) };
}

function page<T>(rows: T[], cursor: string | undefined, criteria: unknown[]) {
  const fingerprint = digest(JSON.stringify(criteria));
  const offset = cursor ? Number(cursor.split('.')[0]) : 0;
  if (cursor && (!Number.isSafeInteger(offset) || offset <= 0 || offset % pageSize ||
      cursor !== String(offset) + '.' + fingerprint)) {
    throw new QueryError('This page belongs to a different search or snapshot. Start at the first page.');
  }
  if (cursor && offset >= rows.length) throw new QueryError('Page outside current results');
  const end = offset + pageSize;
  return { items: rows.slice(offset, end), total: rows.length, next: end < rows.length ? end + '.' + fingerprint : null };
}

// Preserve Devanagari vowel signs and numeric boundaries before choosing a search mode.
const terms = (text: string) => text.normalize('NFKC').toLowerCase()
  .replace(/[०-९]/g, n => String(n.charCodeAt(0) - 0x966))
  .replace(/[^\p{L}\p{M}\p{N}]+/gu, ' ').trim();

// Keep spelling aliases explicit and auditable.
const normalize = (text: string) => terms(text)
  .replace(/जहानाबाद|जेहानाबाद/g, 'jehanabad').replace(/अंबेडकर|अम्बेडकर/g, 'ambedkar')
  .replace(/\bveterinary hospital\b/g, 'animal hospital')
  .replace(/\bcompound wall\b/g, 'boundary wall')
  .replace(/\bstrongroom\b/g, 'strong room').replace(/\bdept\b/g, 'department')
  .replace(/\bexam\b/g, 'examination').replace(/\bpre bid\b/g, 'prebid')
  .replace(/\bsprinkler line\b/g, 'sprinkler piping')
  .replace(/\bchartered accountants?\b/g, 'ca')
  .replace(/नालंदा|नालन्दा/g, 'nalanda').replace(/सुरक्षा/g, 'security')
  .replace(/संग्रहालय/g, 'museum').replace(/सहरसा/g, 'saharsa').replace(/दरभंगा/g, 'darbhanga')
  .replace(/नवादा/g, 'nawada').replace(/बक्सर/g, 'buxar').replace(/छात्रावास/g, 'hostel')
  .replace(/सोशल/g, 'social').replace(/ऑडिट/g, 'audit').replace(/सोसाइटी/g, 'society')
  .replace(/फर्नीचर/g, 'furniture').replace(/\bfurnishing\b/g, 'furniture')
  .replace(/\bmuseium\b/g, 'museum').replace(/\bshowcase\b/g, 'display')
  .replace(/\belephant teeth\b/g, 'ivory').replace(/\bdpr\b/g, 'detailed project report')
  .replace(/\b(boy|girl) s\b/g, '$1s')
  .replace(/\bbhawan\b/g, 'bhavan').replace(/\bseventh\b/g, '7th')
  .replace(/\bbangalore\b/g, 'bengaluru').replace(/\borissa\b/g, 'odisha');

const synonyms = makeSynonyms(normalize);

// Reference keys intentionally use no subject aliases. A compact key may hide
// different serials, e.g. NIT 17 2020 2021 and NIT 1720 2020 21.
const fiscalPrefixes = new Set(['nit', 'enit', 'niq', 'nib', 'rfp', 'rfq', 'rfb', 'rfi', 'eoi', 'ifb', 'itb']);
function reference(text: string) {
  const parts = terms(text);
  const key = parts.replaceAll(' ', '');
  const start = key.search(/\d/);
  if (start < 1 || !fiscalPrefixes.has(key.slice(0, start)) ||
      !/^\d+(?:19|20)\d{2}(?:19|20)?\d{2}$/.test(key.slice(start))) {
    return { key, shape: '', complete: false };
  }
  const numbers = parts.slice(parts.search(/\d/));
  if (!numbers.includes(' ')) return { key, shape: '', complete: true };
  // At least one numeric boundary fixes the width of the final year.
  if (/^\d+ ?(?:19|20)\d{2} ?\d{2}$/.test(numbers)) return { key, shape: 'YY', complete: true };
  if (/^\d+ ?(?:19|20)\d{2} ?(?:19|20)\d{2}$/.test(numbers)) return { key, shape: 'YYYY', complete: true };
  // Other printed groupings can share this key. Retain them for exact lookup
  // without treating a partial query like "NIT 120 2026" as a complete ID.
  return { key, shape: numbers, complete: false };
}

// Administrative names have their own exact lookup. Never use subject synonyms,
// lot keywords, a buyer, a venue, or a city to infer a worksite.
const placeName = (s: string) => s.toLowerCase().normalize('NFD')
  .replace(/(\p{Script=Latin})\p{M}+/gu, '$1').normalize('NFC').trim().replace(/\s+/gu, ' ');

function districtIndex() {
  const pairs = new Set<WorksiteDistrict>();
  const names = new Map<string, Set<WorksiteDistrict>>();
  function add(pair: WorksiteDistrict, aliases: string[] = []) {
    for (const spelling of [pair.district, ...aliases]) {
      const name = placeName(spelling);
      const matches = names.get(name) ?? new Set<WorksiteDistrict>();
      matches.add(pair);
      names.set(name, matches);
    }
    return pair;
  }
  // Both the printed name and a filter resolve against the same frozen release.
  // The directory supplies spellings only. A listed place alone never adds a facet.
  const states = new Map(activeRegions.filter(r => r.kind === 'state' || r.kind === 'ut').map(r => [r.key, r.label]));
  for (const r of activeRegions) {
    const state = r.parent && states.get(r.parent);
    if (state && r.kind === 'district') add({ state, district: r.label }, [r.hi, ...r.aliases].filter(Boolean));
  }
  function resolve(district: string, state?: string) {
    const matches = [...(names.get(placeName(district)) ?? [])].filter(p => !state || p.state === state);
    if (matches.length > 1) throw new QueryError('This district name is ambiguous. Choose a state or union territory and district.');
    return matches[0];
  }
  function register(state: string, district: string) {
    // A verified worksite can be outside the partial directory. Keep its literal pair.
    const pair = resolve(district, state) ?? add({ state, district });
    pairs.add(pair);
    return pair;
  }
  return { register, resolve, pairs };
}

const usableUrl = (v: string) => {
  const u = new URL(v);
  return ['https:', 'http:'].includes(u.protocol) && !u.username && !u.password;
};
function validLocalDate(value: string) {
  return typeof value === 'string' && validDay(value.slice(0, 10)) &&
    /^\d{4}-\d{2}-\d{2}(T(?:[01]\d|2[0-3]):[0-5]\d)?$/.test(value);
}

function validate(t: Tender, lotsChecked: WeakSet<Lot>) {
  if (!/^[a-zA-Z0-9._-]{1,128}$/.test(t.id) || !t.lots.length || !t.title ||
      typeof t.buyer !== 'string' || !t.buyer || t.buyer.trim() !== t.buyer ||
      t.buyer.length > buyerNameLimit || /[\u0000-\u001f\u007f]/.test(t.buyer) ||
      (t.issued !== undefined && !validDay(t.issued)) || !usableUrl(t.source) || new Set(t.lots.map(l => l.id)).size !== t.lots.length) {
    throw new Error('Invalid or ambiguous tender ' + t.id);
  }
  if (t.division !== undefined && (typeof t.division !== 'string' || !t.division.trim())) {
    throw new Error('Invalid division');
  }
  for (const lot of t.lots) {
    // A lot that passed once passes again: its checks read only the lot itself.
    if (lotsChecked.has(lot)) continue;
    validateLot(t, lot);
    lotsChecked.add(lot);
  }
}

function validateLot(t: Tender, lot: Lot) {
  const links = [...lot.evidence, ...lot.changes.map(c => c.evidence)];
  if (lot.submissionStart !== undefined || lot.submissionStartEvidence !== undefined) {
    const start = lot.submissionStart;
    const source = lot.submissionStartEvidence;
    if (!start || !validLocalDate(start) || !source?.label.trim() || !usableUrl(source.url) ||
        (lot.deadline && start.slice(0, 10) > lot.deadline.slice(0, 10)) ||
        (lot.deadline?.includes('T') && start.includes('T') && start > lot.deadline)) {
      throw new Error('Invalid or uncited submission start in ' + t.id);
    }
  }
  if ((lot.emdPercent != null && (!Number.isFinite(lot.emdPercent) || lot.emdPercent < 0 || lot.emdPercent > 100)) ||
      (lot.timeZone !== undefined && lot.timeZone !== 'IST') ||
      !lot.id || links.some(e => !usableUrl(e.url)) || (lot.status && lot.deadline) ||
      (lot.workDistricts !== undefined && (!lot.state?.trim() || lot.district ||
        !Array.isArray(lot.workDistricts) || !lot.workDistricts.length ||
        lot.workDistricts.some(d => typeof d !== 'string' || !d.trim()) ||
        new Set(lot.workDistricts.map(placeName)).size !== lot.workDistricts.length)) ||
      (lot.deadline !== undefined && !validLocalDate(lot.deadline)) ||
      [lot.emd, lot.estimate].some(v => v != null && (!Number.isFinite(v) || v < 0))) {
    throw new Error('Invalid lot in ' + t.id);
  }
}

type Match = { item: Tender; lot: Lot; score: number; position: number; rankIssued: string };
function compare(a: Match, b: Match, sort: Query['sort']) {
  if (sort === 'deadline') {
    const cmp = (a.lot.deadline || '~').localeCompare(b.lot.deadline || '~', 'en', {numeric:true});
    // Unknown dates always come after printed dates, irrespective of collation.
    if (!!a.lot.deadline !== !!b.lot.deadline) return a.lot.deadline ? -1 : 1;
    if (cmp) return cmp;
  }
  if (sort === 'time-left') {
    // Latest closing first; unknown dates always come after printed dates.
    if (!!a.lot.deadline !== !!b.lot.deadline) return a.lot.deadline ? -1 : 1;
    const cmp = (b.lot.deadline || '').localeCompare(a.lot.deadline || '', 'en', {numeric:true});
    if (cmp) return cmp;
  }
  if (sort === 'newest' || sort === 'oldest') {
    // Issued day (descending or ascending), tenders without one after dated ones in both directions, then the later check, then the id.
    if (!!a.rankIssued !== !!b.rankIssued) return a.rankIssued ? -1 : 1;
    if (a.rankIssued !== b.rankIssued) return (a.rankIssued < b.rankIssued) === (sort === 'oldest') ? -1 : 1;
    const ca = a.item.checked ?? '', cb = b.item.checked ?? '';
    if (ca !== cb) return ca < cb ? 1 : -1;
    return a.item.id.localeCompare(b.item.id, 'en');
  }
  if (sort === 'value' || sort === 'value-low') {
    // An unknown estimate is last in both directions; a recorded zero is a value.
    const x = a.lot.estimate, y = b.lot.estimate;
    if ((x == null) !== (y == null)) return x == null ? 1 : -1;
    const cmp = x != null && y != null ? (sort === 'value' ? y - x : x - y) : 0;
    if (cmp) return cmp;
  }
  return b.score - a.score;
}

// L11.11: everything derived from one record or one of its lots alone. A live edition keeps the records it loaded for
// as long as it is served, and every rebuild after a deadline passes sees the same objects with fewer lots, so this is
// computed once per edition (the records key a WeakMap that goes with the edition; nothing is shared between editions).
type LotMemo = {
  districts: string[]; headline: string; words: string; site: string[];
  printed: string; number: number;
};
type RecordMemo = {
  checked: WeakSet<Lot>; lots: WeakMap<Lot, LotMemo>; lotJson: WeakMap<Lot, Buffer>; head: Buffer; tail: Buffer;
  ref: ReturnType<typeof reference>; listingFailed: boolean; stripped: boolean;
};
export type Memo = { records: WeakMap<Tender, RecordMemo>; postings: Postings };
export const newMemo = (): Memo => ({ records: new WeakMap(), postings: newPostings() });
// An opened record is a copy with fewer lots; it is remembered under the loaded record it came from.
const origins = new WeakMap<Tender, Tender>();
const directoryJson = JSON.stringify(directory);

function recordMemo(item: Tender): RecordMemo {
  const parts: string[] = [];
  let jsonBefore = '"lots":';
  for (const [key, value] of Object.entries(item)) {
    if (value === undefined || typeof value === 'function' || typeof value === 'symbol') continue;
    if (key === 'lots') {
      jsonBefore = (parts.length ? parts.join(',') + ',' : '') + '"lots":';
      parts.length = 0;
    } else {
      parts.push(JSON.stringify(key) + ':' + JSON.stringify(value));
    }
  }
  // A listing failure is separate from the last successful observation.
  const listingFailed = register.rows.some(r => r.result === 'failed' && r.checkScope === 'listing' &&
    r.official === item.source && r.buyer === item.buyer && r.records.some(t =>
      t.id === item.id && t.reference === item.reference && t.checked === item.checked));
  return { checked: new WeakSet(), lots: new WeakMap(), lotJson: new WeakMap(), head: Buffer.from(',{' + jsonBefore + '['),
    tail: Buffer.from(']' + (parts.length ? ',' + parts.join(',') : '') + '}'),
    ref: reference(item.reference), listingFailed, stripped: item.hasSourceTrace !== undefined || item.refreshFailed !== undefined };
}

export function makeCatalogue(records: Tender[], asOf: string, mode: 'archive' | 'live' = 'archive', stale = false,
  memo: Memo = newMemo()) {
  const memos = records.map(item => {
    const key = origins.get(item) ?? item;
    let known = memo.records.get(key);
    if (!known) memo.records.set(key, known = recordMemo(key));
    return known;
  });
  // Hash the same bytes as JSON.stringify([asOf, records, directory]), each lot's text encoded once per edition.
  const hash = createHash('sha256').update('[' + JSON.stringify(asOf) + ',[');
  records.forEach((item, i) => {
    const m = memos[i];
    hash.update(i ? m.head : m.head.subarray(1));
    item.lots.forEach((lot, k) => {
      let text = m.lotJson.get(lot);
      if (!text) m.lotJson.set(lot, text = Buffer.from(',' + JSON.stringify(lot)));
      hash.update(k ? text : text.subarray(1));
    });
    hash.update(m.tail);
  });
  const revision = hash.update('],' + directoryJson + ']').digest('base64url').slice(0, 20);
  const byId = new Map<string, Tender>();
  const places = new Set<string>(), types = new Set<string>();
  const worksites = districtIndex();
  const flat: { text: string; number: number }[] = [];
  const index = records.map((item, position) => {
    const m = memos[position];
    validate(item, m.checked);
    // Derive this flag locally. An imported listing cannot declare trusted evidence.
    if (m.stripped) {
      item = { ...item };
      delete item.hasSourceTrace;
      delete item.refreshFailed;
    }
    if (m.listingFailed) item = { ...item, refreshFailed: true };
    // Keep the archive's original tie-break key for existing cursors. A matched
    // trace can supply a date for display and filtering without moving a result.
    const rankIssued = item.issued || '';
    const trace = sourceTraceFor(item);
    if (trace) item = { ...item, issued: trace.issuedOn, hasSourceTrace: true };
    if (byId.has(item.id)) throw new Error('Duplicate tender ID ' + item.id);
    byId.set(item.id, item);
    types.add(item.category);
    const common = [item.reference, item.title, item.buyer, item.category, ...(item.aliases || [])];
    const lots = item.lots.map(lot => {
      const state = lot.state;
      if (state?.trim()) places.add(state);
      let d = m.lots.get(lot);
      if (!d) {
        const asserted = lot.workDistricts ?? (lot.district?.trim() ? [lot.district] : []);
        const location = [lot.city, ...asserted, lot.state];
        const headline = normalize([lot.title, ...location, ...(lot.aliases || [])].join(' '));
        const files = lot.evidence.flatMap(e => [
          e.label, e.note || '', new URL(e.url).pathname.split('/').at(-1) || '',
        ]);
        const words = normalize([...common, headline, ...files,
          lot.estimate != null ? 'estimated value' : '',
          lot.emd != null ? 'emd bid deposit' : '',
          ...lot.changes.map(c => c.evidence.label),
        ].join(' '));
        m.lots.set(lot, d = { districts: asserted, headline: ' ' + headline + ' ', words: ' ' + words + ' ',
          site: normalize(location.join(' ')).split(' '), printed: ' ' + normalize(item.title + ' ' + lot.title) + ' ',
          number: enter(memo.postings, [...new Set(words.split(' ').filter(Boolean))]) });
      }
      const districts = state?.trim() ? d.districts.map(x => worksites.register(state, x.trim())) : [];
      // Padded with spaces so a word start is a plain substring test: ' nali' is found in 'nali' but not 'chinchali'.
      const row = { lot, districts, id: flat.length, headline: d.headline, words: d.words, site: d.site, printed: d.printed };
      flat.push({ text: row.words, number: d.number });
      return row;
    });
    return { item, lots, ref: m.ref, position, rankIssued };
  });
  const vocabulary = makeVocabulary(flat.length, memo.postings);
  flat.forEach(({ number }, id) => vocabulary.add(id, number));
  const references = new Set<string>();
  const fiscalShapes = new Map<string, Set<string>>();
  for (const { ref } of index) {
    references.add(ref.key);
    if (!ref.shape) continue;
    const shapes = fiscalShapes.get(ref.key) ?? new Set<string>();
    shapes.add(ref.shape);
    fiscalShapes.set(ref.key, shapes);
  }
  const hasSubmissionStarts = records.some(t => t.lots.some(l => !!l.submissionStart));
  const states = [...places].sort(), categories = [...types].sort();
  const choices = [...worksites.pairs].sort((a, b) =>
    a.district.localeCompare(b.district, 'en') || a.state.localeCompare(b.state, 'en'));

  // Fold text for finding suggestions only. Even names that look identical
  // after folding retain separate counts and exact filter values.
  const byBuyer = new Map<string, typeof index>();
  for (const row of index) {
    const name = row.item.buyer;
    const group = byBuyer.get(name) ?? [];
    group.push(row);
    byBuyer.set(name, group);
  }
  const fold = (v: string) => v.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}]+/gu, ' ').trim();
  const labels = (names: Iterable<string>, national = false) => [...names].map(name => {
    const alias = national ? nationalDepartments.get(name)?.alias : undefined;
    return { name, count: byBuyer.get(name)?.length ?? 0, text: fold(name + ' ' + (alias || '')) };
  }).sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'en') ||
    (a.name === b.name ? 0 : a.name < b.name ? -1 : 1));
  const archiveLabels = labels(byBuyer.keys());
  // An empty choice is useful only when the directory can route the visitor onward.
  const nationalLabels = labels(nationalDepartments.keys(), true)
    .filter(row => row.count > 0 || nationalDepartments.get(row.name)?.portal);
  // Counts within one worksite state: each tender counts once if any lot is in that state.
  const stateLabelCache = new Map<string, typeof archiveLabels>();
  const stateLabels = (state: string, national: boolean) => {
    if (!states.includes(state)) return []; // an unknown state lists nothing and is never cached
    const key = (national ? 'n:' : 'a:') + state;
    let rows = stateLabelCache.get(key);
    if (!rows) {
      const counts = new Map<string, number>();
      for (const row of index) {
        if (row.lots.some(l => l.lot.state === state)) counts.set(row.item.buyer, (counts.get(row.item.buyer) ?? 0) + 1);
      }
      const base = national ? nationalLabels : archiveLabels;
      rows = base.filter(r => counts.has(r.name)).map(r => ({ ...r, count: counts.get(r.name)! }))
        .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name, 'en') ||
          (a.name === b.name ? 0 : a.name < b.name ? -1 : 1));
      stateLabelCache.set(key, rows);
    }
    return rows;
  };
  function searchBuyers({ q, cursor, scope, state }: BuyerQuery): BuyerResults {
    const buyers = state ? stateLabels(state, !!scope) : scope ? nationalLabels : archiveLabels;
    const tokens = fold(q || '').split(' ').filter(Boolean);
    const matches = !q ? buyers : buyers.filter(row => tokens.length && tokens.every(t => row.text.includes(t)));
    const criteria: unknown[] = scope ? [revision, 'buyers', q, scope, nationalLabels] : [revision, 'buyers', q];
    if (state) criteria.push(['state', state]);
    const { items, total, next } = page(matches, cursor, criteria);
    return { items: items.map(({ name, count }) => ({ name, count })), total, next, asOf };
  }

  // Which lots hold a term: looked up in the word index, or scanned for a phrase or a number.
  const holding = (t: Term) => vocabulary.indexable(t) ? vocabulary.lots(t) : Uint8Array.from(flat, f => has(f.text, t) ? 1 : 0);
  // 1 where a lot holds the typed word, 2 where only a synonym, else 0.
  function resolve({ literal, alts }: Unit) {
    const typed = holding(literal), found = new Uint8Array(typed.length);
    const synonyms = alts.map(holding);
    for (let i = 0; i < found.length; i++) found[i] = typed[i] ? 1 : synonyms.some(h => h[i]) ? 2 : 0;
    return found;
  }
  // Typed word: 10 in the place, 4 in the lot title, else 1, plus 2 in the printed title. A synonym only: 2 or 0.5.
  function unitScore({ literal, alts }: Unit, found: number, headline: string, printed: string, site: string[]) {
    if (found === 1) return (site.includes(literal.text) ? 10 : has(headline, literal) ? 4 : 1) + (has(printed, literal) ? 2 : 0);
    return alts.some(a => site.includes(a.text) || has(headline, a) || has(printed, a)) ? 2 : 0.5;
  }

  function search(query: Query, all = false): Results {
    const { state, district, category, buyer, amended, ids, cursor } = query;
    if (query.city && !state) throw new QueryError('Choose the worksite state for a city.');
    const worksite = district ? worksites.resolve(district, state) : undefined;
    const districts = state ? choices.filter(d => d.state === state) : choices;
    const words = normalize(query.q || '');
    // L11.10: a live browse with no search text and the default order lists the newest tenders first.
    const sort: Query['sort'] = (query.sort ?? 'relevance') === 'relevance' && !words && mode === 'live' ? 'newest' : query.sort ?? 'relevance';
    const allTokens = words.split(' ').filter(Boolean);
    const tokens = allTokens.length > 2 ? allTokens.filter(k => !['ka', 'ki', 'ke', 'का', 'के', 'की'].includes(k)) : allTokens;
    const units = synonyms.units(tokens);
    const found = units.map(resolve);
    const requested = reference(query.q || '');
    // Resolve against the full snapshot before filters can hide a collision.
    const shapes = fiscalShapes.get(requested.key);
    const ambiguous = (shapes?.size ?? 0) > 1;
    const compatible = !requested.shape || (shapes ? shapes.has(requested.shape) : requested.complete);
    const exactOnly = compatible && /\d/.test(requested.key) && references.has(requested.key);
    const absent = (requested.complete && !exactOnly) || (ambiguous && !requested.shape);
    const wanted = ids ? new Set(ids) : undefined;
    const matches: Match[] = [];
    // Empty lookups still go through the usual cursor checks and facet response.
    const candidates = absent ? [] : buyer ? byBuyer.get(buyer) ?? [] : index;
    for (const { item, lots, ref, position, rankIssued } of candidates) {
      if (query.scope && !nationalDepartments.has(item.buyer)) continue;
      if (!matchesNotice(item, query)) continue;
      if ((category && item.category !== category) || (wanted && !wanted.has(item.id))) continue;
      // A partial query can still match other rows by text, never this conflicting ID.
      if (!compatible && ref.key === requested.key) continue;
      const exact = !!requested.key && ref.key === requested.key && (!ambiguous || ref.shape === requested.shape);
      if (exactOnly && !exact) continue;
      let hit: Match | undefined;
      for (const { lot, districts: sites, id, headline, printed, site } of lots) {
        if (!matchesLot(lot, query)) continue;
        if ((state && lot.state !== state) || (query.city && lot.city !== query.city) || (amended && !lot.changes.length)) continue;
        if (district && (!worksite || !sites.includes(worksite))) continue;
        if (query.q && !tokens.length) continue;
        // Favor wording in the printed title over an acronym or vocabulary expansion. A word found only
        // through a synonym scores below the word the visitor typed, so "drain" ranks "drain" above "nali".
        let score = exact ? 1000 : 0;
        if (!exact) {
          for (let u = 0; u < units.length; u++) {
            if (!found[u][id]) { score = -1; break; }
            score += unitScore(units[u], found[u][id], headline, printed, site);
          }
          if (score < 0) continue;
        }
        const candidate = { item, lot, score, position, rankIssued };
        if (!hit || compare(candidate, hit, sort) < 0) hit = candidate;
      }
      if (hit) matches.push(hit);
    }
    // Browse follows editorial order. Search ties use the original issue date then immutable IDs.
    matches.sort((a, b) => compare(a, b, sort) ||
      (!words && sort === 'relevance' ? a.position - b.position :
        b.rankIssued.localeCompare(a.rankIssued) || a.item.id.localeCompare(b.item.id, 'en')));
    // Existing cursors for the same snapshot stay usable without a buyer filter.
    const criteria: unknown[] = [revision, words, state, district, category, !!amended, sort, ids];
    if (buyer) criteria.push(buyer);
    if (query.city) criteria.push(['city', query.city]);
    if (query.scope) criteria.push([query.scope, nationalLabels]);
    for (const key of filterKeys) {
      if (query[key] !== undefined) criteria.push([key, query[key]]);
    }
    // L11.05: `all` answers every match at once, in the same order, for downloads and counts that would otherwise
    // walk every page (1,800 pages for 21,000 tenders blocked the server for seconds). It takes no cursor.
    if (all && cursor) throw new QueryError('Page outside current results');
    const results = all ? { items: matches, total: matches.length, next: null } : page(matches, cursor, criteria);
    const items = results.items.map(({item, lot}) => ({ ...item, matchedLotId: lot.id }));
    const departmentPortal = buyer ? nationalDepartments.get(buyer)?.portal : undefined;
    return { ...results, items, states, districts, categories, asOf, hasSubmissionStarts, mode, ...(stale && { stale: true }),
      ...(departmentPortal && { departmentPortal }) };
  }
  return { revision, search, searchBuyers, findTender: (id: string) => byId.get(id) };
}

// Every view of one edition is derived together, so a response cannot mix editions.
// Only an empty edition takes its date from the manifest. A record must carry its own observation.
export function publish(data: Tender[], empty?: string, mode: 'archive' | 'live' = 'archive', stale = false, memo?: Memo) {
  const snapshot = !data.length ? empty : data.map(t => t.checked ? new Date(t.checked).toISOString().slice(0, 10) : '').sort().at(-1);
  if (!snapshot) throw new Error('Archive must have a dated observation');
  const catalogue = makeCatalogue(data, snapshot, mode, stale, memo);
  const coverage = coverageOf(data, snapshot);
  const statePaths = Object.fromEntries(coverage.jurisdictions.map(
    r => [r.name, '/worksites/' + r.key.toLowerCase()]));
  return { ...catalogue, coverage, statePaths };
}

// staleAfter (epoch ms) comes from the manifest; from then on the edition is withheld as stale.
export type Edition = { digest: string; source: 'live' | 'archive'; refreshFailed: boolean; generatedAt?: string; staleAfter?: number; stale?: boolean };
export type Catalogue = ReturnType<typeof publish> & { edition?: Edition };
type Labelled = Catalogue & { edition: Edition };
type Manifest = { edition: string; file: string; generated_at: string; count: number; stale_after?: string };
const stamp = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,9})?Z$/;

const sha256 = (payload: string | Buffer) => createHash('sha256').update(payload).digest('hex');
const text = (value: unknown, pattern: RegExp) => typeof value === 'string' && pattern.test(value);
const refreshInterval = 30_000;
// Upper bounds on what a refresh will read. A larger edition file is refused.
const editionLimit = 128 * 1024 * 1024, manifestLimit = 4096;  // L10.36: 64 MiB until 16 Dec (live/gepnic_export.py LIMIT)

// A refusal names a short reason. Logs omit paths, JSON snippets and record text.
class Refusal extends Error {}
function attempt<T>(reason: string, step: () => T): T {
  try {
    return step();
  } catch (error) {
    throw error instanceof Refusal ? error : new Refusal(reason, { cause: error });
  }
}
function describe(error: unknown) {
  const cause = error instanceof Refusal ? error.cause : error;
  const kind = cause instanceof Error ? [cause.name, (cause as NodeJS.ErrnoException).code].filter(Boolean).join(' ') : '';
  return (error instanceof Refusal ? error.message : 'unexpected') + (kind ? ' (' + kind + ')' : '');
}

// Live data stays outside the repository, or in its ignored editions folder.
function editionsDir(dir = '') {
  const path = relative(process.cwd(), dir);
  const outside = path === '..' || path.startsWith('..' + sep) || isAbsolute(path);
  if (!isAbsolute(dir) || !(outside || path === 'editions' || path.startsWith('editions' + sep))) {
    throw new Refusal('directory-not-allowed');
  }
  return dir;
}

// Stat before reading, so only a regular file is opened. The digest check catches a later change.
function statFile(path: string, label: string) {
  const info = statSync(path);
  if (!info.isFile()) throw new Refusal(label + '-not-a-file');
  return info;
}

function readManifest(dir: string): Manifest {
  const path = join(dir, 'current.json');
  const manifest = attempt('manifest-unreadable', () => {
    if (statFile(path, 'manifest').size > manifestLimit) throw new Refusal('manifest-too-large');
    return JSON.parse(readFileSync(path, 'utf8'));
  });
  const keys = manifest && typeof manifest === 'object' && Object.keys(manifest).sort().join();
  if (keys !== 'count,edition,file,generated_at' && keys !== 'count,edition,file,generated_at,stale_after' ||
      !text(manifest.edition, /^[0-9a-f]{64}$/) ||
      !text(manifest.file, /^[\w-][\w.-]{0,122}\.json$/) || manifest.file === 'current.json' ||
      !text(manifest.generated_at, stamp) || Number.isNaN(Date.parse(manifest.generated_at)) ||
      (manifest.stale_after !== undefined && (!text(manifest.stale_after, stamp) || Number.isNaN(Date.parse(manifest.stale_after)))) ||
      !Number.isSafeInteger(manifest.count) || manifest.count < 0) {
    throw new Refusal('manifest-invalid');
  }
  return manifest;
}

// A live lot is served until its IST deadline. Without a parseable one it is never served.
function closes(lot: Lot) {
  const time = lot.timeZone === 'IST' && lot.deadline?.length === 16 ? Date.parse(lot.deadline + ':00+05:30') : NaN;
  return Number.isNaN(time) ? -Infinity : time;
}
// Each loaded live edition keeps its records and every lot's closing instant, sorted.
// The memo holds the work every rebuild of this edition shares, and goes with the plan.
const plans = new WeakMap<Catalogue['search'], { records: Tender[]; closing: number[]; memo: Memo }>();
// How many sorted closing instants are at or before time, by binary search.
function passed(closing: number[], time: number) {
  let low = 0, high = closing.length;
  while (low < high) {
    const mid = (low + high) >>> 1;
    if (closing[mid] <= time) low = mid + 1; else high = mid;
  }
  return low;
}
export const openLots = (records: Tender[], time: number) => records.flatMap(t => {
  const lots = t.lots.filter(lot => closes(lot) > time);
  if (!lots.length) return [];
  const copy = { ...t, lots };
  origins.set(copy, t);
  return [copy];
});

// Hash and parse the same bytes. Every record passes the archive checks in makeCatalogue.
function loadEdition(path: string, size: number, { edition, count, generated_at }: Manifest): Labelled {
  if (size > editionLimit) throw new Refusal('edition-too-large');
  const payload = attempt('edition-unreadable', () => readFileSync(path));
  if (sha256(payload) !== edition) throw new Refusal('digest-mismatch');
  const data = attempt('edition-unparsable', () => JSON.parse(payload.toString('utf8')));
  if (!Array.isArray(data) || data.length !== count) throw new Refusal('count-mismatch');
  const memo = newMemo();
  const catalogue = attempt('records-invalid', () => publish(data, generated_at.slice(0, 10), 'live', false, memo));
  const closing: number[] = data.flatMap((t: Tender) => t.lots.map(closes)).sort((x: number, y: number) => x - y);
  plans.set(catalogue.search, { records: data, closing, memo });
  return { ...catalogue, edition: { digest: edition, source: 'live', refreshFailed: false, generatedAt: generated_at } };
}

// Refusals that the same bytes would repeat. Read and file system errors are retried.
const settled = new Set(['digest-mismatch', 'count-mismatch', 'records-invalid', 'edition-unparsable', 'edition-too-large']);

const status = (catalogue: Labelled, refreshFailed: boolean): Labelled => catalogue.edition.refreshFailed === refreshFailed
  ? catalogue : { ...catalogue, edition: { ...catalogue.edition, refreshFailed } };

// Serve one verified edition at a time. A failed refresh keeps the last good
// catalogue and says so. The bundled archive is never labelled as live.
export function liveEditions(dir: string | undefined, archive: Labelled, now = () => Date.now()) {
  let served = archive, checked = -Infinity, failure = '', rejected = '';
  // The closed-out view is rebuilt only when a lot closes, and relabelled only when the edition label changes.
  let view: { plan: object; closed: number; catalogue: Catalogue } | undefined;
  let shown: { view: object; edition: Edition; catalogue: Labelled } | undefined;
  function refresh() {
    let identity = '';
    try {
      const root = editionsDir(dir);
      const manifest = readManifest(root);
      const known = served.edition.source === 'live' && served.edition.digest === manifest.edition &&
        served.coverage.records === manifest.count;
      let next = served;
      if (!known) {
        const path = join(root, manifest.file);
        const { size, mtimeMs } = attempt('edition-unreadable', () => statFile(path, 'edition'));
        identity = [manifest.edition, manifest.file, manifest.count, manifest.generated_at, size, mtimeMs].join(' ');
        // A refused edition is not read again until its manifest or file changes.
        if (identity === rejected) return status(served, true);
        next = loadEdition(path, size, manifest);
      }
      // A new stale_after for the same edition only moves the limit. The catalogue is reused.
      const staleAfter = manifest.stale_after === undefined ? undefined : Date.parse(manifest.stale_after);
      // The same bytes under a re-stamped manifest keep the catalogue but report the new generated_at.
      if (next.edition.staleAfter !== staleAfter || (next.edition.source === 'live' && next.edition.generatedAt !== manifest.generated_at)) {
        const { staleAfter: _, ...edition } = next.edition;
        next = { ...next, edition: { ...edition, ...(next.edition.source === 'live' && { generatedAt: manifest.generated_at }),
          ...(staleAfter !== undefined && { staleAfter }) } };
      }
      failure = '';
      rejected = '';
      return status(next, false);
    } catch (error) {
      rejected = error instanceof Refusal && settled.has(error.message) ? identity : '';
      const reason = describe(error);
      if (reason !== failure) console.error('Live edition refresh failed: ' + reason);
      failure = reason;
      return status(served, true);
    }
  }
  return function current(): Catalogue {
    const time = now();
    // Read the manifest at most once per interval, and again if the clock moves back.
    if (time < checked || time - checked >= refreshInterval) {
      checked = time;
      served = refresh();
    }
    const plan = plans.get(served.search);
    if (!plan) return served;
    // Drop every lot whose deadline has passed. From stale_after on, serve no live records at all.
    const until = served.edition.staleAfter, stale = until !== undefined && time >= until;
    const closed = stale ? Infinity : passed(plan.closing, time);
    if (view?.plan !== plan || view.closed !== closed) {
      view = { plan, closed, catalogue: !closed ? served : publish(stale ? [] : openLots(plan.records, time), served.coverage.asOf, 'live', stale, plan.memo) };
    }
    if (shown?.view !== view || shown.edition !== served.edition) {
      shown = { view, edition: served.edition, catalogue: { ...view.catalogue, edition: stale ? { ...served.edition, stale: true } : served.edition } };
    }
    return shown.catalogue;
  };
}

// Never bundle a local archive into a normal build by accident.
const file = process.env.CONTRACT_ARCHIVE === 'local' ? 'archive.local.json' : 'sample.json';
const payload = readFileSync(join(process.cwd(), 'data', file), 'utf8');
if (process.env.CONTRACT_SNAPSHOT && sha256(payload) !== process.env.CONTRACT_SNAPSHOT) {
  throw new Error('Archive changed since compilation. Build a new release for this edition.');
}
const bundled: Catalogue = publish(JSON.parse(payload));
export const { search, searchBuyers, findTender, revision, coverage, statePaths } = bundled;

// Sample and local builds serve one pinned catalogue. Live mode starts from the
// pinned sample, labelled as the archive, until a verified edition loads.
export const live = process.env.CONTRACT_ARCHIVE === 'live';
export const current: () => Catalogue = live ? liveEditions(process.env.CONTRACT_EDITIONS_DIR,
  { ...bundled, edition: { digest: sha256(payload), source: 'archive', refreshFailed: false } }) : () => bundled;
