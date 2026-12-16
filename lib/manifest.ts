import { parseQuery } from './search.ts';
import { stateCounts } from './reuse.ts';
import { site } from './site.ts';
import type { Edition } from './search.ts';
import type { Query, Results } from './catalogue.ts';

// What the current data is, for other sites. Counts come from the ordinary tenders search, so no second rule exists.
type Search = (query: Query, all?: boolean) => Results;

export const schemaPath = '/schema/tender-v1.json';
export const attributions = [
  'District areas from PIN codes: GeoNames (CC BY 4.0) https://www.geonames.org/',
];
export const idRules = 'A tender id is stable while the tender is listed: gepnic-<portal code>-<portal tender id> for GePNIC portals, ' +
  'bihar-<current tender id> for Bihar, and the printed slug for reviewed sample tenders. Lot ids are unique inside their tender. ' +
  'Store {tender id, lot id, date attached}; re-read by id. A tender no longer returned has closed or was withdrawn.';
export const endpoints = [
  { path: '/api/v1/tenders', description: 'Search tenders, 12 per page; ?ids=a,b,c reads up to 100 tenders by id (private, no-store).' },
  { path: '/api/v1/tenders/{id}', description: 'Read one tender by id; ?lot=<lot id> reads one lot with its detail. 404 when it is no longer listed.' },
  { path: '/api/v1/tenders/{id}/card', description: 'A ready card for one tender or lot (?lot=): JSON by default, or a script-free HTML fragment with ?format=html.' },
  { path: '/api/v1/buyers', description: 'Search buying offices with their tender counts.' },
  { path: '/api/v1/states', description: 'States with at least one tender and their counts.' },
  { path: '/api/v1/districts', description: 'Districts of one state (?state=) with their tender counts.' },
  { path: '/api/v1/export', description: 'Download the filtered tenders, one row per lot, as CSV or NDJSON (?format=).' },
  { path: '/api/v1/feed', description: 'Atom feed of the 50 newest tenders for the same filters as the export (?format=atom), for subscribing.' },
  { path: '/api/v1/completeness', description: 'How many open lots carry district, estimate, EMD and published documents, by state and by central buyer.' },
  { path: '/api/v1/manifest', description: 'This document: schema location, edition, counts, id rules and attribution.' },
] as const;

type Counts = { tenders: number; lots: number; states: number; asOf: string };
// Each edition has its own search function: its counts are kept with it and go when the edition goes.
const memo = new WeakMap<Search, Counts>();

export function manifestCounts(search: Search): Counts {
  const known = memo.get(search);
  if (known) return known;
  // L11.05: one search for every tender, not a walk over its pages.
  const page = search(parseQuery(new URLSearchParams()), true);
  const { asOf, total: tenders } = page;
  let lots = 0;
  for (const item of page.items) lots += item.lots.length;
  const counts = { tenders, lots, states: stateCounts(search).states.length, asOf };
  memo.set(search, counts);
  return counts;
}

export function manifest(search: Search, edition?: Edition) {
  const { asOf, ...counts } = manifestCounts(search);
  return {
    schema: schemaPath,
    schemaVersion: 1,
    site: { name: site().name, url: site().url ?? null },
    asOf,
    edition: edition ? {
      digest: edition.digest, source: edition.source, ...(edition.generatedAt && { generatedAt: edition.generatedAt }),
      refresh: edition.stale ? 'stale' : edition.refreshFailed ? 'failed' : 'ok',
    } : null,
    counts,
    endpoints,
    ids: idRules,
    attribution: attributions,
  };
}
