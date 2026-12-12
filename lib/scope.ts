import type { Tender } from './catalogue.ts';
import snapshot from '../geo/data/directory.json' with { type: 'json' };

type Region = {
  key: string; label: string; parent: string | null; state_code: string | null;
  kind: string; start: string; end: string | null; aliases: string[];
  verified: boolean; evidence: string; hi: string;
};
type Release = { release: string; snapshot: string; regions: Region[] };
export const directory: Release = snapshot;
// The service resolves search labels against this edition. Printed facts keep their original dates.
export function effectiveRegions(edition: Release) {
  return edition.regions.filter(r => r.start <= edition.snapshot && (!r.end || edition.snapshot <= r.end));
}
export function directoryCounts(edition: Release) {
  const dated = effectiveRegions(edition);
  const parents = new Set(dated.filter(r => (r.kind === 'state' || r.kind === 'ut') && r.verified).map(r => r.key));
  const districts = dated.filter(r => r.kind === 'district');
  return {
    namedDistricts: districts.length,
    verifiedDistricts: districts.filter(r => r.verified && r.parent && parents.has(r.parent)).length,
  };
}
export const activeRegions = effectiveRegions(directory).filter(r => r.verified);
const jurisdictions = activeRegions.filter(r => ['state','ut'].includes(r.kind));
if (jurisdictions.length !== 36 || new Set(jurisdictions.map(r => r.key)).size !== 36) {
  throw new Error("Review the national directory before serving the new release.");
}

export function coverageOf(rows: Tender[], asOf: string) {
  const byState = new Map<string, number>();
  let withoutState = 0;
  let withoutDistrict = 0;
  for (const row of rows) {
    const states = new Set(row.lots.flatMap(lot => lot.state ? [lot.state] : []));
    if (!states.size) withoutState++;
    if (!row.lots.some(l => l.state && (l.district || l.workDistricts?.length))) withoutDistrict++;
    for (const state of states) byState.set(state, (byState.get(state) || 0) + 1);
  }
  return {
    directory: {
      release: directory.release, asOf: directory.snapshot,
      ...directoryCounts(directory),
      scope: 'Partial district directory. Searchable worksites require evidence on individual records.',
    },
    asOf, mode: 'archive', jurisdiction: 'India',
    target: 'All publicly advertised government tender types, across every sector',
    buyerFamilies: ['Union', 'States and UTs', 'District and local bodies', 'Public enterprises',
      'Statutory and autonomous bodies', 'Government institutions'],
    sectorExamples: ['Defence', 'Railways', 'Infrastructure', 'Mining', 'Education', 'Health', 'Energy'],
    nationalRecall: null, population: null, collectionStatus: 'offline',
    jurisdictions: jurisdictions.map(r => ({
      key: r.key, name: r.label, kind: r.kind === 'state' ? 'state' : 'union_territory',
      recordsWithKnownWorksite: byState.get(r.label) || 0, liveCoverage: 'unverified',
    })),
    records: rows.length,
    recordsWithoutAssignedWorksiteState: withoutState,
    recordsWithoutAssignedDistrict: withoutDistrict,
    method: 'Archived records may span multiple jurisdictions. Missing evidence is not a count of zero tenders.',
  };
}
