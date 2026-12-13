import { searchPortals } from './portals.ts';

// Exact reviewed labels only. Directory entries are routes for further checking.
// A word like "Central", a place, a portal or an alias cannot qualify an invitation.
const india = searchPortals({ area: 'India' }).items;
function portal(id: string) {
  const entry = india.find(item => item.id === id);
  if (!entry) throw new Error('Missing national portal ' + id);
  return { name: entry.name, url: entry.url };
}

export const nationalDepartments = new Map([
  ['Indian Institute of Technology Kanpur', { alias: 'IIT Kanpur IITK' }],
  ['National Institute of Technology Srinagar', { alias: 'NIT Srinagar NITSRI' }],
  ['Central Public Works Department (CPWD)', { portal: portal('cpwd') }],
  ['Indian Railways', { alias: 'IREPS', portal: portal('ireps') }],
  ['Airports Authority of India (AAI)', { portal: portal('aai') }],
  ['Coal India Limited (CIL)', { portal: portal('cil') }],
  ['Food Corporation of India (FCI)', { portal: portal('fci') }],
  ['Indian Oil Corporation Limited (IOCL)', { portal: portal('iocl') }],
  // The issuer label in scripts/import_archive.py omits the directory's acronym.
  ['Indian Space Research Organisation', { alias: 'ISRO', portal: portal('isro') }],
  ['Inland Waterways Authority of India (IWAI)', { portal: portal('iwai') }],
  ['NTPC Limited', { portal: portal('ntpc') }],
  ['Solar Energy Corporation of India Limited (SECI)', { portal: portal('seci') }],
]);
