import type { Edition } from './search.ts';

// What the Discover page says about a live edition. Sample, local and archive-fallback
// answers return nothing, so the page keeps its archive wording.
// updated and expiredAt are India-time stamps and are absent when the manifest time cannot be trusted.
export type LiveStatus = { stale: boolean; text: string; updated?: string; expiredAt?: string; staleAt?: number };

const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
const iso = /^(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d{1,9})?Z$/;
// A manifest time later than this many ms ahead of the clock is not believed.
const skew = 5 * 60_000;
export const staleText = 'Live listings unavailable · the last edition has expired';

function stamp(time: number) {
  const ist = new Date(time + 330 * 60_000);
  const two = (n: number) => String(n).padStart(2, '0');
  return `${ist.getUTCDate()} ${months[ist.getUTCMonth()]} ${ist.getUTCFullYear()}, ${two(ist.getUTCHours())}:${two(ist.getUTCMinutes())} IST`;
}

// The manifest instant in India time, to the minute: "15 Dec 2026, 13:32 IST".
// An impossible calendar date such as 2026-02-30 is refused, not rolled into March.
export function istStamp(instant: string) {
  const parts = iso.exec(instant);
  if (!parts) return undefined;
  const time = Date.parse(instant);
  if (Number.isNaN(time)) return undefined;
  const at = new Date(time), [year, month, day, hour, minute, second] = parts.slice(1, 7).map(Number);
  if (at.getUTCFullYear() !== year || at.getUTCMonth() + 1 !== month || at.getUTCDate() !== day ||
    at.getUTCHours() !== hour || at.getUTCMinutes() !== minute || at.getUTCSeconds() !== second) return undefined;
  return stamp(time);
}

export function liveStatus(edition?: Edition, now = Date.now()): LiveStatus | undefined {
  if (edition?.source !== 'live') return undefined;
  const made = edition.generatedAt ? istStamp(edition.generatedAt) : undefined;
  // A time in the future says nothing true about freshness.
  const updated = made && Date.parse(edition.generatedAt!) <= now + skew ? made : undefined;
  const expiredAt = edition.staleAfter === undefined || Number.isNaN(edition.staleAfter) ? undefined : stamp(edition.staleAfter);
  const known = { ...(updated && { updated }), ...(expiredAt && { expiredAt }) };
  // A stale edition serves no live records. Never pair that with a fresh-looking time.
  if (edition.stale) return { stale: true, text: staleText, ...known };
  return { stale: false, text: updated ? 'Live public listings · updated ' + updated : 'Live public listings', ...known,
    ...(edition.staleAfter !== undefined && !Number.isNaN(edition.staleAfter) && { staleAt: edition.staleAfter }) };
}

// The same edition after its stale_after instant has passed in an open page.
// An "expired since" time is only kept once it is in the past.
export const asStale = (live: LiveStatus, now = Date.now()): LiveStatus => {
  const { staleAt, expiredAt, ...rest } = live;
  return { ...rest, stale: true, text: staleText, ...(expiredAt && (staleAt === undefined || now >= staleAt) && { expiredAt }) };
};

// What a page shows: stale once the server said so, a search body said so, or the clock passed stale_after.
// Staleness never reverts, so a cached first page cannot bring the listings back.
export function pageStatus(served: LiveStatus | undefined, lapsed: boolean, bodyStale?: boolean, now = Date.now()) {
  const live = served && (served.stale || lapsed || bodyStale) ? asStale(served, now) : served;
  return { live, unavailable: !!live?.stale };
}

// Listings withheld by a stale edition are not shown from a cache, and their count is not claimed.
export function visible<T extends { items: unknown[]; total: number; next: string | null }>(results: T, unavailable: boolean): T {
  return unavailable ? { ...results, items: [], total: 0, next: null } : results;
}

// Milliseconds until stale_after: 0 if already reached, undefined if there is no limit or it is too far to time.
export function lapseDelay(live: LiveStatus | undefined, now = Date.now()) {
  if (live?.staleAt === undefined) return undefined;
  const wait = live.staleAt - now;
  return wait <= 0 ? 0 : wait > 2 ** 31 - 1 ? undefined : wait;
}

// Expired when the search body says so or the page clock has reached stale_after.
export const expired = (live: LiveStatus | undefined, flagged: boolean | undefined, now = Date.now()) =>
  !!live && (live.stale || !!flagged || (live.staleAt !== undefined && now >= live.staleAt));

export function aboutText(live: LiveStatus, total: number) {
  if (live.stale) {
    return 'The last live edition' + (live.updated ? ' (generated ' + live.updated + ')' : '') + ' has expired' +
      (live.expiredAt ? ' (since ' + live.expiredAt + ')' : '') + '. No live listings are shown.';
  }
  return 'This live edition' + (live.updated ? ' was generated ' + live.updated + ' and' : '') + ' has ' + total +
    ' records with a deadline still ahead.';
}
