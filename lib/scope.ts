import type { Tender } from './catalogue.ts';

// Scope is a product commitment. Observation counts are diagnostic only.
const states = [
  'Andhra Pradesh', 'Arunachal Pradesh', 'Assam', 'Bihar', 'Chhattisgarh', 'Goa',
  'Gujarat', 'Haryana', 'Himachal Pradesh', 'Jharkhand', 'Karnataka', 'Kerala',
  'Madhya Pradesh', 'Maharashtra', 'Manipur', 'Meghalaya', 'Mizoram', 'Nagaland',
  'Odisha', 'Punjab', 'Rajasthan', 'Sikkim', 'Tamil Nadu', 'Telangana', 'Tripura',
  'Uttar Pradesh', 'Uttarakhand', 'West Bengal',
];
const territories = [
  'Andaman and Nicobar Islands', 'Chandigarh', 'Dadra and Nagar Haveli and Daman and Diu',
  'Delhi', 'Jammu and Kashmir', 'Ladakh', 'Lakshadweep', 'Puducherry',
];

export function coverageOf(rows: Tender[], asOf: string) {
  const jurisdictions = [...states, ...territories].map(name => ({
    name, kind: states.includes(name) ? 'state' : 'union_territory',
    // Presence of an office or a tender opening venue does not imply a worksite.
    recordsWithKnownWorksite: rows.filter(t => t.lots.some(l => l.state === name)).length,
    liveCoverage: 'unverified',
  }));
  return {
    asOf, mode: 'archive', jurisdiction: 'India',
    target: 'All publicly advertised government tender types, across every sector',
    buyerFamilies: ['Union', 'States and UTs', 'District and local bodies', 'Public enterprises',
      'Statutory and autonomous bodies', 'Government institutions'],
    sectorExamples: ['Defence', 'Railways', 'Infrastructure', 'Mining', 'Education', 'Health', 'Energy'],
    nationalRecall: null, population: null, collectionStatus: 'offline',
    jurisdictions,
    records: rows.length,
    recordsWithoutAssignedWorksiteState: rows.filter(t => t.lots.every(l => !l.state)).length,
    method: 'Archived records may span multiple jurisdictions. Missing evidence is not a count of zero tenders.',
  };
}
