import { parseQuery } from './search.ts';
import { nationalDepartments } from './national.ts';
import { documentsNote } from './cards.ts';
import type { Query, Results, Lot, Tender } from './catalogue.ts';

// How much of the open data carries each field, from the data being served. One search for every tender
// (the L11.05 all-matches read); counts are of lots. Percentages are not stored: the reader computes them.
type Search = (query: Query, all?: boolean) => Results;

export { documentsNote };
export const centralLimit = 30;
// L11.14 The central government's portals: a buyer whose tenders they publish is a central buyer, as is a reviewed
// national department. The Municipal Corporation of Delhi publishes on etenders.gov.in too, and is a local body.
// L10.32 the Ministry of Defence's portal (defproc.gov.in) and IOCL's (iocletenders.nic.in) are central too; L10.33 so are
// the portals of NTPC, CPCL, BEL, BHEL, GRSE, Goa Shipyard, Hindustan Shipyard, Mazagon Dock and MIDHANI.
export const centralPortals = new Set(['etenders.gov.in', 'eprocure.gov.in', 'coalindiatenders.nic.in', 'defproc.gov.in',
  'iocletenders.nic.in', 'eprocurentpc.nic.in', 'cpcletenders.nic.in', 'eprocurebel.co.in', 'eprocurebhel.co.in',
  'eprocuregrse.co.in', 'eprocuregsl.nic.in', 'eprocurehsl.nic.in', 'eprocuremdl.nic.in', 'eprocuremidhani.nic.in']);
const localBodies = new Set(['Municipal Corporation of Delhi']);
const host = (url: string) => { try { return new URL(url).hostname; } catch { return ''; } };
export const isCentral = (item: Tender) => nationalDepartments.has(item.buyer)
  || (centralPortals.has(host(item.source)) && !localBodies.has(item.buyer));
// Central sources this service does not read, and why (shown under the table; not data, so not in the API).
export const centralUnread: [string, string][] = [
  ['CPWD', 'its tender portal answers automated requests with a scripted challenge'],
  ['Indian Railways (IREPS)', 'its tender search requires a captcha'],
  ['NBCC and DFCCIL', 'their websites forbid automated reading (robots.txt)'],
  ['RITES, RailTel, Konkan Railway and NHIDCL', 'their websites fail secure-connection (TLS) checks'],
];

type Fields = { lots: number; withEstimate: number; withDocuments: number };
export type StateRow = Fields & { state: string; tenders: number; withDistrict: number; withEmd: number; departments: number };
export type CentralRow = Fields & { buyer: string; tenders: number; states: number };
export type Totals = Fields & { tenders: number; states: number; departments: number; withDistrict: number; withEmd: number };
export type Completeness = { asOf: string; states: StateRow[]; central: CentralRow[]; totals: Totals };

const byName = (a: string, b: string) => a.localeCompare(b, 'en') || (a === b ? 0 : a < b ? -1 : 1);
const has = (lot: Lot) => ({
  district: typeof lot.district === 'string' && lot.district.trim() !== '',
  estimate: typeof lot.estimate === 'number',
  emd: typeof lot.emd === 'number',
  documents: lot.notes.some(note => note.startsWith(documentsNote)),
});

// Each edition has its own search function: the answer is kept with it and goes when the edition goes.
const memo = new WeakMap<Search, Completeness>();

export function completeness(search: Search): Completeness {
  const known = memo.get(search);
  if (known) return known;
  const page = search(parseQuery(new URLSearchParams()), true);
  type State = { tenders: Set<string>; lots: number; district: number; estimate: number; emd: number; documents: number; buyers: Set<string> };
  type Central = { tenders: number; lots: number; estimate: number; documents: number; states: Set<string> };
  const states = new Map<string, State>();
  const central = new Map<string, Central>();
  const buyers = new Set<string>();
  const totals = { tenders: page.items.length, lots: 0, withDistrict: 0, withEstimate: 0, withEmd: 0, withDocuments: 0 };
  for (const item of page.items) {
    buyers.add(item.buyer);
    const national = isCentral(item);
    let row: Central | undefined;
    if (national) {
      row = central.get(item.buyer) ?? central.set(item.buyer, { tenders: 0, lots: 0, estimate: 0, documents: 0, states: new Set() }).get(item.buyer)!;
      row.tenders++;
    }
    for (const lot of item.lots) {
      const f = has(lot);
      totals.lots++; totals.withDistrict += +f.district; totals.withEstimate += +f.estimate; totals.withEmd += +f.emd; totals.withDocuments += +f.documents;
      if (row) { row.lots++; row.estimate += +f.estimate; row.documents += +f.documents; if (lot.state?.trim()) row.states.add(lot.state); }
      const name = lot.state?.trim() ? lot.state : undefined;
      if (!name) continue;
      const s = states.get(name) ?? states.set(name, { tenders: new Set(), lots: 0, district: 0, estimate: 0, emd: 0, documents: 0, buyers: new Set() }).get(name)!;
      s.tenders.add(item.id); s.buyers.add(item.buyer); s.lots++;
      s.district += +f.district; s.estimate += +f.estimate; s.emd += +f.emd; s.documents += +f.documents;
    }
  }
  const stateRows = [...states].map(([state, s]) => ({
    state, tenders: s.tenders.size, lots: s.lots, withDistrict: s.district, withEstimate: s.estimate, withEmd: s.emd,
    withDocuments: s.documents, departments: s.buyers.size,
  })).sort((a, b) => b.tenders - a.tenders || byName(a.state, b.state));
  const centralRows = [...central].map(([buyer, c]) => ({
    buyer, tenders: c.tenders, lots: c.lots, withEstimate: c.estimate, withDocuments: c.documents, states: c.states.size,
  })).sort((a, b) => b.tenders - a.tenders || byName(a.buyer, b.buyer)).slice(0, centralLimit);
  const answer = { asOf: page.asOf, states: stateRows, central: centralRows, totals: { ...totals, states: stateRows.length, departments: buyers.size } };
  memo.set(search, answer);
  return answer;
}
