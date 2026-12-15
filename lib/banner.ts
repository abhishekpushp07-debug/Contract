import type { Edition } from './search.ts';

// What the Discover page says about a live edition. Sample, local and archive-fallback
// answers return nothing, so the page keeps its archive wording.
export type LiveStatus = { stale: boolean; updated: string; text: string };

const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

// The manifest instant in India time, to the minute: "15 Dec 2026, 13:32 IST".
export function istStamp(instant: string) {
  const time = Date.parse(instant);
  if (Number.isNaN(time)) return undefined;
  const ist = new Date(time + 330 * 60_000);
  const two = (n: number) => String(n).padStart(2, '0');
  return `${ist.getUTCDate()} ${months[ist.getUTCMonth()]} ${ist.getUTCFullYear()}, ${two(ist.getUTCHours())}:${two(ist.getUTCMinutes())} IST`;
}

export function liveStatus(edition?: Edition): LiveStatus | undefined {
  if (edition?.source !== 'live' || !edition.generatedAt) return undefined;
  const updated = istStamp(edition.generatedAt);
  if (!updated) return undefined;
  // A stale edition serves no live records. Never pair that with a fresh-looking time.
  return edition.stale
    ? { stale: true, updated, text: 'Live listings are being refreshed · currently unavailable' }
    : { stale: false, updated, text: 'Live public listings · updated ' + updated };
}
