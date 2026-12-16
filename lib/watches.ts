import type { Results, Tender } from "./catalogue.ts";
import { filterKeys, parseFilters, readFilters, validDay } from "./filters.ts";

export const watchKey = "contract.watches.v1";
export const maxWatches = 12;
const maxTenders = 100;
const maxChanges = 250;
const limits: Record<string, number> = {
  q: 160, scope: 12, state: 100, district: 100, city: 100, category: 100, buyer: 256, amended: 1, sort: 12,
  ids: 128, ...Object.fromEntries(filterKeys.map(k => [k, 32])),
};

type Change = {
  tender: string; reference: string; lot: string;
} & ({ kind: "deadline"; from: string; to: string; occurrence?: number; issuerOrder?: string } | { kind: "cancelled" | "withdrawn" } | { kind: "notice"; issued: string });

export type Watch = {
  version: 1; query: string; paused: boolean; checked: string; count: number;
  history: Change[]; alerts: Change[]; unresolved?: true;
  baseline: { tender: string; lot: string; deadline: string | null }[];
};

function check(test: unknown): asserts test {
  if (!test) throw new Error("Invalid archive watch");
}
function label(s: string, max: number) {
  return typeof s === "string" && !!s.trim() && s.length <= max && !/[\u0000-\u001f\u007f]/.test(s);
}
function validId(value: string) {
  return label(value, 128) && /^[a-zA-Z0-9._-]+$/.test(value);
}

// Sorted search criteria are the stable ID. Cursors, layout, Saved membership and UI state never enter it.
export function watchQuery(values: Record<string, string>) {
  const params = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    check(Object.hasOwn(limits, key) && typeof value === "string");
    if (value) {
      check(label(value, limits[key]));
      params.set(key, value.trim());
    }
  }
  check(!params.has("ids") || (params.size === 1 && validId(params.get("ids")!)));
  check(!params.has("city") || params.has("state"));
  check(!params.has("scope") || params.get("scope") === "national");
  check(!params.has("amended") || params.get("amended") === "1");
  check(!params.has("sort") || ["value", "value-low", "deadline", "time-left", "oldest"].includes(params.get("sort")!));
  parseFilters(readFilters(k => params.get(k) ?? ""));
  params.sort();
  return params.toString();
}

function validDeadline(value: string) {
  return label(value, 16) && validDay(value.slice(0, 10)) &&
    /^\d{4}-\d{2}-\d{2}(T(?:[01]\d|2[0-3]):[0-5]\d)?$/.test(value);
}

function shape(row: object, keys: string) {
  const expected = keys.split(" ");
  check(Object.keys(row).length === expected.length && expected.every(key => Object.hasOwn(row, key)));
}

function validateChange(c: Change) {
  const fields = "tender reference lot kind";
  if (c.kind === "deadline") {
    shape(c, fields + " from to" + (c.occurrence === undefined ? "" : " occurrence") +
      (c.issuerOrder === undefined ? "" : " issuerOrder"));
    if (c.issuerOrder !== undefined) {
      check(c.occurrence !== undefined && label(c.issuerOrder, 12) &&
        (/^#[1-9][0-9]{0,8}$/.test(c.issuerOrder) || validDay(c.issuerOrder)));
    }
    if (c.occurrence !== undefined) check(Number.isSafeInteger(c.occurrence) && c.occurrence >= 2 && c.occurrence <= maxChanges);
  } else shape(c, fields + (c.kind === "notice" ? " issued" : ""));
  check(validId(c.tender) && label(c.reference, 512) && label(c.lot, 128));
  if (c.kind === "deadline") check(validDeadline(c.from) && validDeadline(c.to) && c.from !== c.to);
  else if (c.kind === "notice") check(typeof c.issued === "string" && validDay(c.issued));
  else check(c.kind === "withdrawn" || c.kind === "cancelled");
}

export function changeId(c: Change) {
  return JSON.stringify([c.tender, c.lot, c.kind, ...(c.kind === "deadline" ? [c.from, c.to, c.occurrence ?? 1] : [])]);
}

export function readWatches(raw: string | null): Watch[] {
  if (raw === null) return [];
  check(raw.length <= 1_000_000);
  const watches: Watch[] = JSON.parse(raw);
  check(Array.isArray(watches) && watches.length <= maxWatches);
  const ids = new Set<string>();
  for (const w of watches) {
    shape(w, "version query paused checked count history alerts baseline" + (w.unresolved === true ? " unresolved" : ""));
    check(w.version === 1 && typeof w.paused === "boolean" && typeof w.query === "string" &&
      w.query.length <= 20000 && !ids.has(w.query) &&
      watchQuery(Object.fromEntries(new URLSearchParams(w.query))) === w.query);
    ids.add(w.query);
    check(Number.isSafeInteger(w.count) && w.count >= 0 && w.count <= maxTenders &&
      typeof w.checked === "string" && validDay(w.checked));
    check(Array.isArray(w.baseline) && w.baseline.length <= maxChanges);
    const id = new URLSearchParams(w.query).get("ids");
    const targets = new Set<string>();
    const tenders = new Set<string>();
    for (const b of w.baseline) {
      shape(b, "tender lot deadline");
      check(!id || b.tender === id);
      tenders.add(b.tender);
      targets.add(JSON.stringify([b.tender, b.lot]));
      check(validId(b.tender) && label(b.lot, 128) && (b.deadline === null || validDeadline(b.deadline)));
    }
    check(tenders.size === w.count && targets.size === w.baseline.length && (id || w.baseline.length === w.count));
    for (const items of [w.history, w.alerts]) {
      check(Array.isArray(items) && items.length <= maxChanges);
      for (const change of items) {
        validateChange(change);
        check(!id || change.tender === id);
        if (items === w.history) check(change.kind !== "notice" && targets.has(JSON.stringify([change.tender, change.lot])));
      }
      check(new Set(items.map(changeId)).size === items.length);
    }
  }
  return watches;
}

// An archive can repeat the same order under another URL. A display host, link
// fragment or free-form caption alone cannot establish that an order is newer.
function issuerOrder(label: string) {
  const number = label.match(/^(?:(?:issuer )?(?:order|amendment|revision|corrigendum|correction|addendum)\s*(?:no\.?\s*)?|c)[#:\s-]*0*([1-9][0-9]{0,8})$/);
  if (number) return "#" + number[1];
  const day = label.replace(/^(?:issuer )?(?:order|amendment|revision|corrigendum|correction|addendum)(?: dated)? /, "")
    .replace(/ (?:corrigendum|correction|amendment|extension)$/, "");
  if (validDay(day)) return day;
  const printed = day.match(/^(\d{1,2}) ([a-z]+) (\d{4})$/);
  if (!printed) return;
  const months = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"];
  const month = months.findIndex(m => m === printed[2] || m.slice(0, 3) === printed[2]) + 1;
  const date = [printed[3], String(month).padStart(2, "0"), printed[1].padStart(2, "0")].join("-");
  return validDay(date) ? date : undefined;
}

function newerOrder(previous: string | undefined, next: string) {
  if (!previous || previous.startsWith("#") !== next.startsWith("#")) return false;
  return previous.startsWith("#") ? Number(previous.slice(1)) < Number(next.slice(1)) : previous < next;
}

function snapshot(tenders: Tender[], allLots: boolean, checked: string) {
  const baseline: Watch["baseline"] = [];
  const changes = new Map<string, Change>();
  let unresolved = false;
  function add(c: Change) {
    validateChange(c);
    changes.set(changeId(c), c);
    check(changes.size <= maxChanges);
  }
  for (const tender of tenders) {
    check(validId(tender.id) && label(tender.reference, 512) && Array.isArray(tender.lots) &&
      tender.lots.length <= maxChanges && new Set(tender.lots.map(l => l.id)).size === tender.lots.length);
    if (tender.issued !== undefined) check(typeof tender.issued === "string" && validDay(tender.issued));
    const lots = allLots ? tender.lots : tender.lots.filter(lot => lot.id === tender.matchedLotId);
    check(allLots ? lots.length > 0 : lots.length === 1);
    for (const lot of lots) {
      check(label(lot.id, 128) && Array.isArray(lot.changes) && lot.changes.length <= maxChanges);
      if (lot.deadline !== undefined) check(validDeadline(lot.deadline));
      if (lot.status !== undefined) check(!lot.deadline && (lot.status === "cancelled" || lot.status === "withdrawn"));
      const target = { tender: tender.id, reference: tender.reference, lot: lot.id };
      check(baseline.length < maxChanges);
      // Count a reinstatement only after a reversal and a distinct later issuer
      // order. Keep the v1 occurrence index stable across mirrored catalogues.
      const movements = new Map<string, { count: number; order?: string }>();
      const citations = new Set<string>();
      let last: string | undefined;
      let lastOrder: string | undefined;
      for (const { from, to, evidence } of lot.changes) {
        check(label(evidence?.url, 2048) && label(evidence.label, 512));
        check(validDeadline(from) && validDeadline(to));
        if (from === to) continue;
        const pair = JSON.stringify([from, to]);
        const caption = evidence.label.normalize("NFKC").trim().toLowerCase().replace(/\s+/g, " ");
        const order = issuerOrder(caption);
        // Only an issuer reference can match across distinct documents. A
        // generic title such as “Corrigendum” can cover many different orders.
        const citation = JSON.stringify([pair, order ?? [caption, evidence.url]]);
        if (citations.has(citation)) continue;
        citations.add(citation);
        const seen = movements.get(pair);
        if (seen) {
          if (last !== from) continue;
          if (!order || !newerOrder(seen.order, order) || !newerOrder(lastOrder, order) ||
              (!order.startsWith("#") && order > checked)) {
            unresolved = true;
            continue;
          }
        }
        check(last === undefined || last === from);
        const count = (seen?.count ?? 0) + 1;
        movements.set(pair, { count, order });
        last = to;
        lastOrder = order;
        add({ ...target, kind: "deadline", from, to, ...(seen ? { occurrence: count, issuerOrder: order } : {}) });
      }
      // A changed closing with no supporting step needs review even when a
      // repeated URL hid the candidate. Retain the last reconstructible date
      // so a subsequent verified order can still produce a single alert.
      let deadline = lot.deadline ?? null;
      if (deadline && last && deadline !== last) {
        unresolved = true;
        deadline = last;
      }
      baseline.push({ tender: tender.id, lot: lot.id, deadline });
      if (lot.status) add({ ...target, kind: lot.status });
    }
  }
  return { history: [...changes.values()], baseline, unresolved };
}

// Do not promote historical repairs or undated new matches to fresh notice alerts.
// Establish a fresh baseline on creation and resume. Missing results do not imply cancellation.
export function compareArchive(query: string, items: Tender[], checked: string, previous?: Watch): Watch {
  const params = new URLSearchParams(query);
  check(watchQuery(Object.fromEntries(params)) === query);
  const tenderId = params.get("ids");
  check(!previous || previous.query === query);
  check(!tenderId || items.every(t => t.id === tenderId));
  check(items.length <= maxTenders && new Set(items.map(t => t.id)).size === items.length &&
    typeof checked === "string" && validDay(checked) && (!previous || previous.checked <= checked));
  const { history, baseline, unresolved } = snapshot(items, !!tenderId, checked);
  const prior = new Set([...(previous?.history ?? []), ...(previous?.alerts ?? [])].map(changeId));
  const added: Change[] = [];
  if (previous && !previous.paused) {
    for (const item of items) {
      if (previous.baseline.some(b => b.tender === item.id)) continue;
      if (item.issued && validDay(item.issued) && previous.checked < item.issued && item.issued <= checked) {
        const first = baseline.find(b => b.tender === item.id)!;
        const notice: Change = { kind: "notice", tender: item.id, reference: item.reference, lot: first.lot, issued: item.issued };
        if (!prior.has(changeId(notice))) added.push(notice);
      }
    }
    for (const old of previous.baseline) {
      const current = baseline.find(b => b.tender === old.tender && b.lot === old.lot);
      if (!current) continue;
      const chain: Change[] = [];
      let deadline = old.deadline;
      for (const change of history) {
        if (change.tender !== old.tender || change.lot !== old.lot || prior.has(changeId(change))) continue;
        if (change.kind === "deadline") {
          if (deadline === change.from) {
            chain.push(change);
            deadline = change.to;
          }
        } else added.push(change);
      }
      if (deadline === current.deadline) added.push(...chain);
    }
  }
  const alerts = [...added, ...(previous?.alerts ?? [])];
  check(alerts.length <= maxChanges);
  return { version: 1, query, paused: false, count: items.length, history, alerts, checked, baseline,
    ...(unresolved && { unresolved: true }) };
}

// The live edition has expired: its listings are withheld, so there is nothing to compare.
export class StaleEdition extends Error {}

// Explicit visitor action only. Run the site's own same-lot matcher, including every page.
export async function checkArchive(query: string, signal: AbortSignal, previous?: Watch) {
  const params = new URLSearchParams(query);
  check(watchQuery(Object.fromEntries(params)) === query);
  let remaining = 2 * 1024 * 1024;
  let first: Results | undefined;
  const items: Tender[] = [];
  for (;;) {
    const res = await fetch("/api/v1/tenders?" + params, {
      signal, cache: "no-store", credentials: "omit", mode: "same-origin", redirect: "error",
    });
    if (!res.ok) throw new Error("Archive unavailable");
    // Count actual decoded bytes, including when the server omits Content-Length.
    check(res.body && res.headers.get("content-type")?.split(";")[0] === "application/json");
    const reader = res.body.getReader();
    const decoder = new TextDecoder("utf-8", { fatal: true });
    let body = "";
    try {
      for (;;) {
        const chunk = await reader.read();
        if (chunk.done) break;
        remaining -= chunk.value.byteLength;
        check(remaining >= 0);
        body += decoder.decode(chunk.value, { stream: true });
      }
    } finally {
      await reader.cancel();
    }
    const page: Results = JSON.parse(body + decoder.decode());
    first ??= page;
    if (page.stale) throw new StaleEdition();
    check((page.mode === "archive" || page.mode === "live") && page.mode === first.mode && page.asOf === first.asOf && page.total === first.total &&
      Number.isSafeInteger(page.total) && page.total <= maxTenders && Array.isArray(page.items));
    check(page.items.length <= maxTenders);
    items.push(...page.items);
    check(items.length <= page.total && new Set(items.map(t => t.id)).size === items.length);
    if (page.next === null) {
      check(items.length === page.total);
      return compareArchive(query, items, page.asOf, previous);
    }
    check(page.items.length > 0 && label(page.next, 80));
    params.set("cursor", page.next);
  }
}
