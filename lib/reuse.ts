import { parseQuery } from './search.ts';
import type { Query, Results } from './catalogue.ts';

// Counts for other sites: each is the total of the ordinary tenders search, so no second rule exists.
type Search = (query: Query) => Results;
const ask = (search: Search, params: Record<string, string>) => search(parseQuery(new URLSearchParams(params)));
const byName = (a: string, b: string) => a.localeCompare(b, 'en') || (a === b ? 0 : a < b ? -1 : 1);

export function stateCounts(search: Search) {
  const all = ask(search, {});
  const states = all.states
    .map(state => ({ state, open: ask(search, { state }).total }))
    .filter(row => row.open > 0)
    .sort((a, b) => b.open - a.open || byName(a.state, b.state));
  return { asOf: all.asOf, states };
}

export function districtCounts(search: Search, state: string) {
  // An unknown state has no districts in the facet, so nothing is counted for it.
  const facet = ask(search, { state });
  const districts = facet.districts
    .map(({ district }) => ({ district, open: ask(search, { state, district }).total }))
    .filter(row => row.open > 0);
  return { asOf: facet.asOf, state, districts };
}
