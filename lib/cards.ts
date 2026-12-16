import type { Lot, Results, Tender } from './catalogue.ts';

export type Place = { state: string; district?: string; city?: string };
export type Landing = { place: Place; results: Results };
export type StatePaths = Record<string, string>;

// The paths identify places, not issuers. Never construct a city from another field.
export function worksitePath(paths: StatePaths, { state, district, city }: Place) {
  if (!Object.hasOwn(paths, state) || (district && city)) return;
  const name = city || district;
  if (name && (name.length > 100 || name === '.' || name === '..' || /[\/\\\p{Cc}]/u.test(name))) return;
  return paths[state] + (name ? (city ? '/city/' : '/district/') + encodeURIComponent(name) : '');
}

export function lotPath(id: string, lot: string) {
  return '/?' + new URLSearchParams({ tender: id, lot }).toString();
}

export function correction(lot: Lot) {
  if (!lot.changes.length || lot.status) return;
  const last = lot.changes.at(-1)!;
  if (lot.changes.some((c, i) => i && c.from !== lot.changes[i-1].to) || last.to !== lot.deadline) {
    return null; // The projection does not agree with its correction chain.
  }
  return last.evidence;
}

// Both the Bihar note and the GePNIC note (live/eproc2_export.py DOCS_NOTE, live/gepnic_export.py GEPNIC_DOCS_NOTE) start so.
export const documentsNote = 'Documents published with this tender';

export function documents(lot: Lot) {
  const files = new Map<string, string>();
  for (const e of [...lot.evidence, ...(lot.submissionStartEvidence ? [lot.submissionStartEvidence] : []),
    ...lot.changes.map(c => c.evidence)]) {
    const id = e.url.split('#')[0];
    const access = e.access === 'mirrored' ? 'mirrored' : 'source-only';
    if (files.get(id) !== 'source-only') files.set(id, access);
  }
  const mirrored = [...files.values()].filter(v => v === 'mirrored').length;
  const linked = files.size - mirrored;
  // L11.13: a portal that lists its documents by name (GePNIC: no public link to them) is not "No file attached".
  return [mirrored && mirrored + ' mirrored', linked && linked + ' source-only'].filter(Boolean).join(' · ')
    || (lot.notes.some(note => note.startsWith(documentsNote)) ? 'Documents listed on the portal' : 'No file attached');
}

export function sourceFor(tender: Tender, lot: Lot) {
  // A register URL can cover many unrelated notices. Prefer the matched lot's
  // first official citation and retain its original fragment and label.
  return lot.evidence[0] ?? { label: 'Issuer page', url: tender.source };
}

const india = new Intl.DateTimeFormat("en-GB", {
  year: "numeric", month: "short", day: "numeric", hour: "2-digit", minute: "2-digit",
  timeZone: "Asia/Kolkata", hourCycle: "h23"
});
const calendar = new Intl.DateTimeFormat("en-GB", {
  day: "numeric", month: "short", year: "numeric", timeZone: "UTC"
});

function instant(value?: string) {
  if (!value || !/^\d{4}-\d{2}-\d{2}T(?:[01]\d|2[0-3]):[0-5]\d(?::[0-5]\d(?:\.\d+)?)?(?:Z|[+-]\d{2}:\d{2})$/.test(value) ||
      !Number.isFinite(Date.parse(value)) || new Date(value.slice(0, 10)).toISOString().slice(0, 10) !== value.slice(0, 10)) return;
  return Date.parse(value);
}

export function checkedAt(value?: string) {
  const time = instant(value);
  return time === undefined ? undefined : india.format(new Date(time)) + " IST";
}

function overAgeLimit({ checkPolicy: policy, buyer, source, checked }: Tender) {
  if (!policy || policy.buyer !== buyer || policy.source !== source || policy.checked !== checked ||
      !Number.isSafeInteger(policy.maxAgeMinutes) || policy.maxAgeMinutes <= 0) return false;
  const start = instant(checked), end = instant(policy.asOf);
  if (start === undefined || end === undefined || end < start) return false;
  const elapsed = end - start;
  const limit = policy.maxAgeMinutes * 60000;
  if (elapsed !== limit) return elapsed > limit;
  // Date.parse keeps milliseconds. Compare the remaining digits on a tie.
  const fraction = (value: string) => (value.match(/\.(\d+)/)?.[1] ?? "").slice(3).replace(/0+$/, "");
  return fraction(policy.asOf) > fraction(policy.checked);
}

export function checkWarning(tender: Tender) {
  const stale = overAgeLimit(tender);
  if (tender.refreshFailed === true) return stale ? "Refresh failed · Stale listing" : "Refresh failed · Last known record";
  return stale ? "Stale listing" : undefined;
}

export function issuerTime(value: string, zone?: 'IST') {
  const [day, clock] = value.split("T");
  const date = calendar.format(new Date(day));
  if (!clock) return date;
  const offset = clock.match(/(Z|[+-]\d{2}:\d{2})$/)?.[1];
  const label = offset === "Z" ? "UTC" : offset === "+05:30" ? "IST" :
    offset ? "UTC" + offset : zone ?? "issuer local";
  return date + " · " + clock.slice(0, 5) + " " + label;
}

const money = new Intl.NumberFormat("en-IN", { maximumFractionDigits: 2 });
/** "₹1,23,45,678": the site's one money format (Indian grouping, up to two decimals). */
export const rupees = (value: number) => "₹" + money.format(value);
