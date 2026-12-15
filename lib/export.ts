import { QueryError, parseQuery } from './search.ts';
import { lotPath } from './cards.ts';
import { site } from './site.ts';
import type { Query, Results } from './catalogue.ts';

// Downloads for spreadsheets and programs: one row per lot of every tender the ordinary search matches.
type Search = (query: Query, all?: boolean) => Results;
export type Format = 'csv' | 'ndjson';

/** Production limits. Tests lower them and put them back. */
export const limits = { rows: 50_000, kept: 64, bytes: 64 * 1024 * 1024 };  // kept: bodies; bytes: their total UTF-16 length
export class TooLarge extends Error {}

export const columns = ['tender_id', 'lot_id', 'permalink', 'reference', 'title', 'buyer', 'division', 'category', 'state', 'district',
  'issued', 'deadline', 'time_zone', 'estimate_inr', 'emd_inr', 'source_url', 'checked', 'notes'] as const;
type Row = Record<typeof columns[number], string | number | null>;

export const types: Record<Format, string> = { csv: 'text/csv; charset=utf-8', ndjson: 'application/x-ndjson; charset=utf-8' };
export const attribution = 'District areas from PIN codes: GeoNames (CC BY 4.0)';

// Parameters that describe a public selection. q, ids and paging are never exported.
const personal = ['q', 'ids'];
const allowed = new Set(['format', 'scope', 'state', 'city', 'district', 'category', 'buyer', 'amended',
  'estimateMin', 'estimateMax', 'emdMin', 'emdMax', 'startFrom', 'startTo', 'closingFrom', 'closingTo', 'issuedFrom', 'issuedTo',
  'estimateUnknown', 'emdUnknown', 'deadline', 'publication', 'documents', 'lotStatus', 'lots', 'trace']);

/** The shared reading of a public selection: refusals, one format from `formats`, the query and its canonical form. */
export function parseSelection<F extends string>(params: URLSearchParams, formats: readonly F[], choose: string): { format: F; query: Query; canonical: string } {
  for (const name of params.keys()) {
    if (personal.includes(name)) throw new QueryError('Search text and saved selections are not exported');
    if (name === 'cursor') throw new QueryError('Exports are not paged');
  }
  for (const name of params.keys()) if (!allowed.has(name)) throw new QueryError('Unexpected or repeated search parameter');
  const given = params.getAll('format');
  const format = formats.find(f => f === given[0]);
  if (given.length !== 1 || format === undefined) throw new QueryError(choose);
  const rest = new URLSearchParams([...params].filter(([name]) => name !== 'format'));
  const query = parseQuery(rest);
  const canonical = format + '?' + new URLSearchParams([...rest].sort(([a], [b]) => a < b ? -1 : a > b ? 1 : 0)).toString();
  return { format, query, canonical };
}

export const parseExport = (params: URLSearchParams) => parseSelection<Format>(params, ['csv', 'ndjson'], 'Choose format csv or ndjson');

export function rowsFor(search: Search, query: Query, limit = limits.rows) {
  const rows: Row[] = [];
  // L11.05: one search for every match, not a walk over its pages.
  const page = search({ ...query, cursor: undefined }, true);
  const asOf = page.asOf;
  for (const t of page.items) for (const l of t.lots) {
    if (rows.length >= limit) throw new TooLarge();
    rows.push({
      tender_id: t.id, lot_id: l.id, permalink: lotPath(t.id, l.id), reference: t.reference, title: l.title, buyer: t.buyer,
      division: t.division ?? null, category: t.category, state: l.state ?? null, district: l.district ?? null,
      issued: t.issued ?? null, deadline: l.deadline ?? null, time_zone: l.timeZone ?? null,
      estimate_inr: l.estimate ?? null, emd_inr: l.emd ?? null, source_url: t.source, checked: t.checked ?? null,
      notes: l.notes.length ? l.notes.join(' | ') : null,
    });
  }
  return { rows, asOf };
}

// Formula guard: every text cell (a string) that starts with = + - @ tab or CR gets a leading apostrophe.
// Numbers are written bare, and ISO dates start with a digit, so neither is touched.
export const guard = (text: string) => /^[=+\-@\t\r]/.test(text) ? "'" + text : text;
const cell = (value: string | number | null) => {
  if (value === null) return '';
  const text = typeof value === 'number' ? String(value) : guard(value);
  return /[",\r\n]/.test(text) ? '"' + text.replaceAll('"', '""') + '"' : text;
};

export function render(rows: Row[], format: Format, origin: string) {
  const full = rows.map(r => ({ ...r, permalink: origin + r.permalink }));
  if (format === 'ndjson') return full.map(r => JSON.stringify(r) + '\n').join('');
  return '﻿' + [columns.join(','), ...full.map(r => columns.map(c => cell(r[c])).join(','))].join('\r\n') + '\r\n';
}

const slug = (text: string) => text.normalize('NFKD').replace(/[^\x00-\x7f]/g, '').toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 40);
export function filename(query: Query, asOf: string, format: Format) {
  const named = [query.state, query.district, query.city, query.category, query.buyer].map(v => slug(v ?? '')).filter(Boolean);
  const others = Object.keys(query).some(k => !['state', 'district', 'city', 'category', 'buyer', 'sort', 'cursor', 'q', 'ids'].includes(k) && query[k as keyof Query]);
  if (others) named.push('filtered');
  return `tenders-${named.join('-') || 'all'}-${asOf}.${format}`;
}

export type Made = { body: string; count: number; name: string; asOf: string };
const memo = new WeakMap<Search, { states?: string[]; made: Map<string, Made> }>();

/** For tests: how many bodies are kept for this edition. */
export const keptExports = (search: Search) => memo.get(search)?.made.size ?? 0;
/** For tests: the total length of the bodies kept for this edition. */
export const keptLength = (search: Search) => [...(memo.get(search)?.made.values() ?? [])].reduce((n, m) => n + m.body.length, 0);

// The body is built once per edition and selection. The origin is part of the key because permalinks carry it.
export function produce(search: Search, query: Query, canonical: string, format: Format, origin: string): Made {
  const kept = memo.get(search) ?? memo.set(search, { made: new Map() }).get(search)!;
  const key = origin + ' ' + canonical;
  const known = kept.made.get(key);
  if (known) return known;
  const { rows, asOf } = rowsFor(search, query);
  const made = { body: render(rows, format, origin), count: rows.length, name: filename(query, asOf, format), asOf };
  // An answer for a state the edition does not list is given, never kept.
  const states = kept.states ??= search({}).states;
  // Kept within both bounds, oldest first out; a body over a quarter of the byte bound is never kept.
  if ((!query.state || states.includes(query.state)) && made.body.length <= limits.bytes / 4) {
    let size = made.body.length;
    for (const m of kept.made.values()) size += m.body.length;
    while (kept.made.size && (kept.made.size >= limits.kept || size > limits.bytes)) {
      const oldest = kept.made.keys().next().value!;
      size -= kept.made.get(oldest)!.body.length;
      kept.made.delete(oldest);
    }
    kept.made.set(key, made);
  }
  return made;
}

const LOOPBACK = /^(localhost|127(?:\.\d{1,3}){3}|\[::1\])(?::\d+)?$/i;
const HOST = /^[a-z0-9.-]+(?::\d{1,5})?$/i;
/** The public origin permalinks use: the proxy's X-Forwarded-Proto and X-Forwarded-Host when present, else the Host
 * header, else the request URL. A loopback or malformed host gives '' (relative permalinks), never a link that only
 * works on the server itself. No domain is hard-coded: the site may move. */
export function publicOrigin(request: Request) {
  const configured = site().url;  // a configured canonical host is the truth: it beats forwarded headers
  if (configured) return configured;
  const url = new URL(request.url);
  const first = (name: string) => request.headers.get(name)?.split(',')[0].trim() || '';
  const proto = first('x-forwarded-proto').toLowerCase();
  const scheme = proto === 'https' || proto === 'http' ? proto : url.protocol.slice(0, -1);
  const host = (first('x-forwarded-host') || first('host') || url.host).toLowerCase();
  return HOST.test(host) && !LOOPBACK.test(host) ? scheme + '://' + host : '';
}
