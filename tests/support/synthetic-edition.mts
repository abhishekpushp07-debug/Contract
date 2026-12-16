import type { Tender } from '../../lib/catalogue.ts';

// A reproducible live-shaped edition: tenders of 1-3 lots with printed titles, states, districts, evidence
// files and IST deadlines spread over three days from 2026-12-16 09:00. Used by the L11.11 equality test and benchmark.
const states: [string, string[]][] = [['Bihar', ['Patna', 'Gaya', 'Darbhanga', 'Nalanda', 'Buxar']],
  ['Uttar Pradesh', ['Lucknow', 'Kanpur Nagar', 'Agra', 'Varanasi']], ['Odisha', ['Khordha', 'Cuttack', 'Puri']],
  ['Karnataka', ['Bengaluru Urban', 'Mysuru']], ['Maharashtra', ['Pune', 'Nagpur', 'Thane']]];
const works = ['Construction of boundary wall', 'Repair of road', 'Supply of furniture', 'Annual maintenance of lift',
  'Procurement of medical consumables', 'Renovation of hostel building', 'Drain cleaning and nali repair',
  'Security services for office', 'Installation of sprinkler line', 'Audit by chartered accountants'];
const buyers = ['Public Works Department', 'Bihar State Building Construction Corporation Ltd.', 'Rural Development Department',
  'Nagar Nigam', 'District Hospital Society', 'Zila Parishad', 'Irrigation Department', 'Health Department'];

export function syntheticRecords(count = 21_000, seed = 7): Tender[] {
  let s = seed;
  const rand = (n: number) => { s = (s * 1664525 + 1013904223) >>> 0; return s % n; };
  return Array.from({ length: count }, (_, i): Tender => {
    const [state, districts] = states[rand(states.length)];
    const work = works[rand(works.length)];
    const lots = Array.from({ length: 1 + rand(3) }, (_, k) => {
      const day = 16 + rand(3), hour = 9 + rand(10), minute = rand(4) * 15;
      const district = districts[rand(districts.length)];
      return { id: String(k + 1).padStart(2, '0'), title: work + ' at ' + district + ' ward ' + rand(90) + ' package ' + (k + 1),
        changes: rand(9) ? [] : [{ from: '2026-12-15T10:00', to: '2026-12-16T10:00',
          evidence: { label: 'Corrigendum ' + rand(5), url: 'https://example.gov.in/c/' + i + '.pdf' } }],
        evidence: [{ label: 'Tender document ' + i, url: 'https://example.gov.in/t/' + i + '-' + k + '.pdf', note: 'Page 1 gives the cost.' }],
        notes: ['Documents published with this tender: NIT and BOQ'],
        ...(rand(3) ? { state, district } : { state, workDistricts: [districts[0], districts[1]] }),
        ...(rand(4) ? { estimate: 100_000 * (1 + rand(500)), emd: 2_000 * (1 + rand(50)) } : {}),
        timeZone: 'IST' as const,
        deadline: '2026-12-' + day + 'T' + String(hour).padStart(2, '0') + ':' + String(minute).padStart(2, '0') };
    });
    return { id: 'syn-' + i, reference: 'NIT-' + rand(900) + '/2026-27/' + i, buyer: buyers[rand(buyers.length)],
      source: 'https://example.gov.in/n/' + i, checked: '2026-12-16T0' + rand(6) + ':00:00.000000+00:00',
      issued: '2026-12-' + String(1 + rand(15)).padStart(2, '0'), title: work + ' for ' + state + ' division ' + rand(300),
      category: ['Works', 'Goods', 'Services'][rand(3)], lots, aliases: rand(2) ? ['alias ' + rand(50)] : [] };
  });
}
