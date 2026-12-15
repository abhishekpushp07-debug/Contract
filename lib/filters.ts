// Shared by the archive search and the filter form. URL values are always strings.
import type { Lot, Tender } from './catalogue.ts';

export class QueryError extends Error {}

export const choices = {
  estimateUnknown: { include: 'Include unknown estimates', exclude: 'Exclude unknown estimates', only: 'Unknown estimates only' },
  emdUnknown: { include: 'Include unknown EMD', exclude: 'Exclude unknown EMD', only: 'Unknown EMD only' },
  deadline: { known: 'Closing date recorded', unknown: 'Closing date unknown' },
  publication: { known: 'Issue date recorded', unknown: 'Issue date unknown' },
  documents: { linked: 'Documents linked', missing: 'No documents linked' },
  lotStatus: { withdrawn: 'Withdrawn', cancelled: 'Cancelled', unmarked: 'No withdrawal or cancellation recorded' },
  lots: { single: 'Single lot', multiple: 'Multiple lots' },
  trace: { available: 'Archived instructions available', missing: 'No archived instructions' },
} as const;
// Live editions carry no archive. Same keys, wording without it.
export const liveTrace = { available: 'Instructions available', missing: 'No instructions' } as const;
export const amounts = {
  estimateMin: 'Minimum estimate', estimateMax: 'Maximum estimate',
  emdMin: 'Minimum EMD', emdMax: 'Maximum EMD',
};
export const dates = {
  startFrom: 'Submission start from', startTo: 'Submission start to',
  closingFrom: 'Closing from', closingTo: 'Closing to', issuedFrom: 'Issued from', issuedTo: 'Issued to',
};
export type Filters = { [K in keyof typeof choices]?: keyof typeof choices[K] }
  & Partial<Record<keyof typeof amounts, number>> & Partial<Record<keyof typeof dates, string>>;
export type FilterFields = Record<keyof Filters, string>;

const keys = <T extends object>(fields: T) => Object.keys(fields) as (keyof T)[];
export const filterKeys = keys({ ...amounts, ...dates, ...choices });
export function readFilters(get: (key: keyof Filters) => string | undefined): FilterFields {
  return Object.fromEntries(filterKeys.map(key => [key, get(key) || ''])) as FilterFields;
}

export function validDay(day: string) {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(day) || day.startsWith('0000')) return false;
  const parsed = new Date(day);
  return Number.isFinite(parsed.getTime()) && parsed.toISOString().slice(0, 10) === day;
}

export class FilterError extends QueryError {
  field: keyof Filters;
  constructor(field: keyof Filters, message: string) {
    super(message);
    this.field = field;
  }
}

export function parseFilters(fields: FilterFields): Filters {
  const result: Filters = {};
  for (const key of keys(choices)) {
    const raw = fields[key];
    if (!raw) continue;
    if (!Object.hasOwn(choices[key], raw)) throw new FilterError(key, 'Invalid selection for ' + key + '.');
    Object.assign(result, { [key]: raw });
  }
  for (const key of keys(amounts)) {
    const raw = fields[key];
    if (!raw) continue;
    if (!/^\d{1,13}(?:\.\d{1,2})?$/.test(raw)) {
      throw new FilterError(key, amounts[key] + ' must be in rupees, with up to 13 digits and two decimal places.');
    }
    result[key] = Number(raw);
  }
  for (const key of keys(dates)) {
    const raw = fields[key];
    if (!raw) continue;
    if (!validDay(raw)) throw new FilterError(key, dates[key] + ' must be a valid date in YYYY-MM-DD format.');
    result[key] = raw;
  }
  for (const kind of ['estimate', 'emd'] as const) {
    const lo = result[`${kind}Min`], hi = result[`${kind}Max`];
    if (lo !== undefined && hi !== undefined && lo > hi) {
      throw new FilterError(`${kind}Max`, amounts[`${kind}Max`] + ' must be at least the minimum.');
    }
    if ((lo !== undefined || hi !== undefined) && result[`${kind}Unknown`] === 'only') {
      throw new FilterError(`${kind}Unknown`, 'Clear the range to see only unknown amounts.');
    }
  }
  if (result.startFrom && result.startTo && result.startFrom > result.startTo) {
    throw new FilterError('startTo', 'The end of the submission start range must be on or after its start.');
  }
  for (const [kind, field, title] of [['closing', 'deadline', 'closing'], ['issued', 'publication', 'issue']] as const) {
    const start = result[`${kind}From`], end = result[`${kind}To`];
    if (start && end && start > end) {
      throw new FilterError(`${kind}To`, 'The end of the ' + title + ' date range must be on or after its start.');
    }
    if ((start || end) && result[field] === 'unknown') {
      throw new FilterError(field, 'Clear the ' + title + ' date range to see unknown dates.');
    }
  }
  return result;
}

function amount(value?: number, lo?: number, hi?: number, unknown?: Filters['estimateUnknown']) {
  if (value == null) return unknown ? unknown !== 'exclude' : lo === undefined && hi === undefined;
  return unknown !== 'only' && (lo === undefined || value >= lo) && (hi === undefined || value <= hi);
}

function day(value?: string, start?: string, end?: string, recorded?: Filters['deadline']) {
  if (!value) return !start && !end && recorded !== 'known';
  return recorded !== 'unknown' && (!start || value >= start) && (!end || value <= end);
}

export function matchesNotice(t: Tender, f: Filters) {
  return day(t.issued, f.issuedFrom, f.issuedTo, f.publication)
    && (!f.lots || (t.lots.length > 1) === (f.lots === 'multiple'))
    && (!f.trace || !!t.hasSourceTrace === (f.trace === 'available'));
}

export function matchesLot(lot: Lot, f: Filters) {
  return amount(lot.estimate, f.estimateMin, f.estimateMax, f.estimateUnknown)
    && amount(lot.emd, f.emdMin, f.emdMax, f.emdUnknown)
    && day(lot.submissionStart?.slice(0, 10), f.startFrom, f.startTo)
    && day(lot.deadline?.slice(0, 10), f.closingFrom, f.closingTo, f.deadline)
    // Linked means evidence links only; files the issuer's portal lists (lot.portalFiles) have no link and never count.
    && (!f.documents || !!(lot.evidence.length || lot.submissionStartEvidence) === (f.documents === 'linked'))
    && (!f.lotStatus || (lot.status || 'unmarked') === f.lotStatus);
}
