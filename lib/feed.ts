import { lotPath, issuerTime, checkedAt } from './cards.ts';
import { attribution, parseSelection } from './export.ts';
import type { Query, Results, Tender } from './catalogue.ts';

// An Atom feed of the newest tenders for one public selection, for other sites to subscribe to.
type Search = (query: Query, all?: boolean) => Results;

export const FEED_ENTRIES = 50;

export const parseFeed = (params: URLSearchParams) => parseSelection(params, ['atom'] as const, 'Choose format atom');

// Newest issue date first; then newest check, then id. A tender without an issue date follows the dated ones.
const later = (a?: string, b?: string) => a === b ? 0 : a === undefined ? 1 : b === undefined ? -1 : a < b ? 1 : -1;
export const byNewest = (a: Tender, b: Tender) => later(a.issued, b.issued) || later(a.checked, b.checked) || (a.id < b.id ? -1 : a.id > b.id ? 1 : 0);

export function feedTenders(search: Search, query: Query) {
  const page = search({ ...query, cursor: undefined }, true);
  return { tenders: [...page.items].sort(byNewest).slice(0, FEED_ENTRIES), asOf: page.asOf };
}

export const feedTitle = (query: Query) =>
  ['Open tenders', ...[query.state, query.district, query.buyer, query.category].filter(Boolean)].join(' · ');

const valid = (value?: string): value is string => checkedAt(value) !== undefined;
export function feedUpdated(tenders: Tender[], asOf: string, generatedAt?: string) {
  if (generatedAt) return generatedAt;
  const checks = tenders.map(t => t.checked).filter(valid);
  const newest = checks.reduce<string | undefined>((n, c) => n === undefined || Date.parse(c) > Date.parse(n) ? c : n, undefined);
  return newest ?? asOf + 'T00:00:00Z';
}

// XML 1.0 forbids C0 controls except tab, LF and CR, U+FFFE, U+FFFF and unpaired surrogates.
const invalid = /[\u0000-\u0008\u000B\u000C\u000E-\u001F￾￿]|[\uD800-\uDBFF](?![\uDC00-\uDFFF])|(?<![\uD800-\uDBFF])[\uDC00-\uDFFF]/g;
const marks: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&apos;' };
export const xml = (text: string) => text.replace(invalid, '').replace(/[&<>"']/g, c => marks[c]);

const money = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });

function summary(t: Tender) {
  const lot = t.lots[0];
  return [t.buyer, lot.state, lot.district,
    lot.deadline && !lot.status ? 'closes ' + issuerTime(lot.deadline, lot.timeZone) : undefined,
    lot.estimate === undefined ? undefined : 'estimate ₹' + money.format(lot.estimate)].filter(Boolean).join(' · ');
}

export function renderAtom(tenders: Tender[], { origin, selfPath, title, updated, id }: { origin: string; selfPath: string; title: string; updated: string; id: string }) {
  const entries = tenders.map(t => {
    const stamp = valid(t.checked) ? t.checked : t.issued ? t.issued + 'T00:00:00Z' : updated;
    return [
      '<entry>',
      `<id>urn:contract:tender:${xml(t.id)}</id>`,
      `<title>${xml(t.lots.length === 1 ? t.lots[0].title : t.title)}</title>`,
      `<link rel="alternate" href="${xml(origin + lotPath(t.id, t.lots[0].id))}"/>`,
      `<updated>${xml(stamp)}</updated>`,
      ...(t.issued ? [`<published>${xml(t.issued)}T00:00:00Z</published>`] : []),
      `<author><name>${xml(t.buyer)}</name></author>`,
      `<category term="${xml(t.category)}"/>`,
      `<summary type="text">${xml(summary(t))}</summary>`,
      '</entry>',
    ].join('\n');
  });
  return [
    '<?xml version="1.0" encoding="UTF-8"?>',
    '<feed xmlns="http://www.w3.org/2005/Atom">',
    `<id>${xml(id)}</id>`,
    `<title>${xml(title)}</title>`,
    `<updated>${xml(updated)}</updated>`,
    `<link rel="self" href="${xml(origin + selfPath)}"/>`,
    `<rights>${xml(attribution)}</rights>`,
    ...entries,
    '</feed>',
    '',
  ].join('\n');
}
