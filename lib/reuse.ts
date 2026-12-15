import { parseQuery } from './search.ts';
import type { Query, Results } from './catalogue.ts';

// Counts for other sites: each is the total of the ordinary tenders search, so no second rule exists.
type Search = (query: Query, all?: boolean) => Results;
const ask = (search: Search, params: Record<string, string>) => search(parseQuery(new URLSearchParams(params)));
const byName = (a: string, b: string) => a.localeCompare(b, 'en') || (a === b ? 0 : a < b ? -1 : 1);

// Each edition has its own search function: its counts are kept with it and go when the edition goes.
// Districts are kept only for a state the edition lists, so at most one entry per state (36).
type Counts = { states?: ReturnType<typeof countStates>; districts: Map<string, ReturnType<typeof countDistricts>> };
const memo = new WeakMap<Search, Counts>();
const kept = (search: Search) => memo.get(search) ?? memo.set(search, { districts: new Map() }).get(search)!;

export function stateCounts(search: Search) {
  const counts = kept(search);
  return counts.states ??= countStates(search);
}

export function districtCounts(search: Search, state: string) {
  const counts = kept(search);
  const known = counts.districts.get(state);
  if (known) return known;
  const answer = countDistricts(search, state);
  if (stateCounts(search).states.some(row => row.state === state)) counts.districts.set(state, answer);
  return answer;
}

/** For tests: how many district answers are kept for this edition. */
export const keptDistricts = (search: Search) => memo.get(search)?.districts.size ?? 0;

function countStates(search: Search) {
  const all = ask(search, {});
  const states = all.states
    .map(state => ({ state, open: ask(search, { state }).total }))
    .filter(row => row.open > 0)
    .sort((a, b) => b.open - a.open || byName(a.state, b.state));
  return { asOf: all.asOf, states };
}

function countDistricts(search: Search, state: string) {
  // An unknown state has no districts in the facet, so nothing is counted for it.
  const facet = ask(search, { state });
  const districts = facet.districts
    .map(({ district }) => ({ district, open: ask(search, { state, district }).total }))
    .filter(row => row.open > 0);
  return { asOf: facet.asOf, state, districts };
}
