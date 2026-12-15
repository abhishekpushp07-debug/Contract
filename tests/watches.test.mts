import test from "node:test";
import assert from "node:assert/strict";
import type { Tender } from "../lib/catalogue.ts";
import { parseQuery, search } from "../lib/search.ts";
import { checkArchive, StaleEdition, compareArchive, readWatches, watchQuery } from "../lib/watches.ts";

const query = watchQuery({ q: "museum", district: "Saharsa", state: "Bihar", category: "Building works",
  estimateMin: "1", estimateUnknown: "include", emdUnknown: "exclude", sort: "value" });
const record = search(parseQuery(new URLSearchParams(query))).items[0];

function edition(count: number): Tender {
  const t = structuredClone(record);
  const lot = t.lots.find(l => l.id === t.matchedLotId)!;
  if (count < lot.changes.length) lot.deadline = lot.changes[count].from;
  lot.changes = lot.changes.slice(0, count);
  return t;
}

test("preserve full same-lot search while excluding cursor, layout, selection and Saved IDs", () => {
  assert.equal(record.matchedLotId, "02");
  assert.equal(query, "category=Building+works&district=Saharsa&emdUnknown=exclude&estimateMin=1&estimateUnknown=include&q=museum&sort=value&state=Bihar");
  const none = watchQuery({ scope: "national", estimateUnknown: "only", lots: "single", emdUnknown: "include" });
  assert.equal(parseQuery(new URLSearchParams(none)).estimateUnknown, "only");
  for (const field of ["view", "cursor", "layout", "tender", "token", "constructor"]) {
    assert.throws(() => watchQuery({ [field]: "bad" }));
  }
  const invalid: Record<string, string>[] = [{ ids: "x,y" }, { ids: "x", q: "works" }, { city: "A" },
    { emdUnknown: "only", emdMax: "1" }, { sort: "random" }, { subject: "bad" }];
  for (const values of invalid) {
    assert.throws(() => watchQuery(values));
  }
});

test("replay two documented corrections from the watched lot, one alert per change", () => {
  const first = compareArchive(query, [edition(0)], "2026-05-01");
  assert.equal(first.alerts.length, 0);
  const latest = edition(2);
  const changes = latest.lots[1].changes;
  changes.push({ ...changes[0], evidence: { label: "Mirror", url: "https://mirror.example/1" } });
  const both = compareArchive(query, [latest], "2026-12-11", first);
  assert.equal(both.history.length, 2);
  assert.deepEqual(both.alerts.map(c => c.kind === "deadline" && [c.lot, c.from, c.to]),
    [["02", "2026-06-10T15:00", "2026-06-15T15:00"], ["02", "2026-06-15T15:00", "2026-06-22T15:00"]]);
  const saved = readWatches(JSON.stringify([both]))[0];
  assert.deepEqual(compareArchive(query, [latest], "2026-12-11", saved), both);
  const paused = compareArchive(query, [latest], "2026-12-11", { ...first, paused: true });
  assert.equal(paused.alerts.length, 0);
  assert.equal(paused.history.length, 2);
  assert.throws(() => compareArchive(query, [latest], "2026-01-01", saved));
  const unrelated = edition(2);
  unrelated.lots[1].changes.shift();
  assert.equal(compareArchive(query, [unrelated], "2026-12-11", first).alerts.length, 0);
});

test("direct watches cover all lots while a worksite watches only its matching lot", () => {
  const direct = watchQuery({ ids: record.id });
  const a = compareArchive(direct, [record], "2026-12-11");
  const b = compareArchive(query, [record], "2026-12-11");
  const cancelled = edition(2);
  delete cancelled.lots[0].deadline;
  cancelled.lots[0].status = "cancelled";
  const unlisted = compareArchive(direct, [], "2026-12-12", a);
  assert.deepEqual(unlisted.alerts, []);
  assert.deepEqual(compareArchive(query, [cancelled], "2026-12-12", b).alerts, []);
  const hit = compareArchive(direct, [cancelled], "2026-12-12", a);
  assert.deepEqual(hit.alerts.map(c => [c.lot, c.kind]), [["01", "cancelled"]]);
  assert.deepEqual(compareArchive(direct, [cancelled], "2026-12-12", hit).alerts, hit.alerts);
  assert.throws(() => compareArchive(direct, [{ ...record, id: "X" }], "2026-12-12", a));
});

test("old or undated records are never first-publication alerts", () => {
  const first = compareArchive("", [], "2026-11-30");
  const next = compareArchive("", [record, { ...record, id: "old", issued: undefined },
    { ...record, id: "fresh", issued: "2026-12-10" }], "2026-12-11", first);
  assert.deepEqual(next.alerts.map(c => [c.tender, c.kind]), [["fresh", "notice"]]);
});

test("invalid or newer stored watches cannot broaden a search", async () => {
  const valid = compareArchive(query, [record], "2026-12-11");
  for (const patch of [{ version: 2 }, { query: "q=a&q=b" }, { query: "cursor=bad" }, { paused: 1 },
    { history: [{ ...valid.history[0], from: "2026-02-30" }] }, { baseline: null }]) {
    assert.throws(() => readWatches(JSON.stringify([{ ...valid, ...patch }])));
  }
  assert.throws(() => readWatches(JSON.stringify([valid, valid])));
  assert.throws(() => readWatches("1".repeat(1_000_001)));
  await assert.rejects(checkArchive("access_token=unsupported", new AbortController().signal));
});

test("bounded archive reads reject bad pages, invalid data and excessive streams without touching saved state", async t => {
  const previous = compareArchive(query, [record], "2026-12-11");
  const before = JSON.stringify(previous);
  const page = { mode: "archive", items: [record], total: 1, asOf: "2026-12-11", next: null };
  let raw = JSON.stringify(page);
  let reads = 0;
  t.mock.method(globalThis, "fetch", async (url: string, init: RequestInit) => {
    assert.ok(url.startsWith("/api/v1/tenders?"));
    assert.equal(init.credentials, "omit");
    assert.equal(init.mode, "same-origin");
    reads++;
    return new Response(raw, { headers: { "Content-Type": "application/json" } });
  });
  const run = () => checkArchive(query, new AbortController().signal, previous);
  assert.deepEqual(await run(), previous);
  for (const response of ["{", raw + " ".repeat(2 * 1024 * 1024),
    JSON.stringify({ ...page, items: [] }), JSON.stringify({ ...page, total: 101 }),
    JSON.stringify({ ...page, items: [{ ...record, matchedLotId: "absent" }] }),
    JSON.stringify({ ...page, items: [{ ...record, lots: null }] }),
    JSON.stringify({ ...page, next: "cycle" })]) {
    raw = response;
    await assert.rejects(run());
  }
  assert.equal(reads, 9);
  assert.equal(JSON.stringify(previous), before);
  for (const patch of [{ extra: "unsupported" }, { count: 3 }, { baseline: [] },
    { query: "ids=other" }, { alerts: [{ ...previous.history[0], token: "unsupported" }] }]) {
    assert.throws(() => readWatches(JSON.stringify([{ ...previous, ...patch }])));
  }
});

test("a new cited extension after reversal is distinct from syndicated copies of the same step", () => {
  const a = "2026-11-05T11:00", b = "2026-11-12T11:00";
  const item = edition(0);
  const lot = item.lots[1];
  lot.deadline = a;
  const baseline = compareArchive(query, [item], "2026-11-01");
  let state = baseline;
  for (const [i, to] of [b, a, b].entries()) {
    const change = { from: lot.deadline!, to, evidence: { label: "Order " + (i + 1), url: "https://board.example/" + i } };
    lot.changes.push(change, { ...change, evidence: { ...change.evidence, url: "https://mirror.example/" + i } });
    lot.deadline = to;
    state = compareArchive(query, [item], "2026-11-04", state);
    assert.equal(state.history.length, i + 1);
    assert.equal(state.alerts.length, i + 1);
    if (i === 0) assert.equal(Object.hasOwn(state.alerts[0], "occurrence"), false);
    state = readWatches(JSON.stringify([state]))[0];
    assert.deepEqual(compareArchive(query, [item], "2026-11-04", state), state);
  }
  assert.equal(state.alerts[0].kind === "deadline" && state.alerts[0].occurrence, 2);
  lot.changes.push(...lot.changes);
  assert.equal(compareArchive(query, [item], "2026-11-04", baseline).alerts.length, 3);
  assert.throws(() => readWatches(JSON.stringify([{ ...state, alerts: [{ ...state.alerts[0], occurrence: 0 }] }])));
});

test("a second catalogue of a full reversal is still two issuer orders", () => {
  const a = "2026-11-05T15:00", b = "2026-11-12T15:00";
  const item = edition(0);
  const lot = item.lots[1];
  lot.deadline = a;
  const baseline = compareArchive(query, [item], "2026-10-31");
  const source = (host: string, labels: readonly string[]) => [[a, b], [b, a]].map(([from, to], i) => ({
    from, to, evidence: { label: labels[i], url: "https://" + host + ".example/" + i },
  }));
  for (const [issuer, mirror, unresolved] of [
    [["Issuer order dated 1 Nov", "Issuer order dated 2 Nov"], ["Issuer order dated 1 Nov", "Issuer order dated 2 Nov"], true],
    [["Amendment 1", "Amendment 2"], [" ISSUER   ORDER No. 001 ", "C02"], false],
    [["1 November 2026 corrigendum", "2 Nov 2026 extension"], ["Issuer order dated 2026-11-01", "02 November 2026 correction"], false],
  ] as const) {
    lot.changes = source("issuer", issuer);
    const first = compareArchive(query, [item], "2026-11-03", baseline);
    assert.equal(first.alerts.length, 2);
    lot.changes.push(...source("other", mirror));
    const second = compareArchive(query, [item], "2026-11-04", first);
    assert.deepEqual(second.alerts, first.alerts);
    assert.deepEqual(second.history, first.history);
    // The first pair of captions lacks a year. Withhold ambiguous repeats.
    assert.equal(!!second.unresolved, unresolved);
    assert.equal(compareArchive(query, [item], "2026-11-04", baseline).alerts.length, 2);
  }
});

test("only a newer comparable issuer reference can reinstate the same dates", () => {
  const a = "2026-11-05T15:00", b = "2026-11-12T15:00";
  const item = edition(0);
  const lot = item.lots[1];
  lot.deadline = a;
  const baseline = compareArchive(query, [item], "2026-10-31");
  lot.changes = [[a, b], [b, a]].map(([from, to], i) => ({
    from, to, evidence: { label: (i + 1) + " November 2026 corrigendum", url: "https://board.example/" + i },
  }));
  const first = compareArchive(query, [item], "2026-11-03", baseline);
  for (const label of ["Other copy", "Order 5", "31 February 2026 corrigendum", "2026-10-31", "2026-11-02", "2027-01-01"]) {
    lot.changes[2] = { from: a, to: b, evidence: { label, url: "https://another.example/unknown" } };
    const held = compareArchive(query, [item], "2026-11-04", first);
    assert.equal(held.unresolved, true);
    assert.deepEqual(held.alerts, first.alerts);
    assert.deepEqual(readWatches(JSON.stringify([held]))[0], held);
  }
  lot.deadline = b;
  lot.changes[2] = { from: a, to: b, evidence: { label: "Issuer order dated 2026-11-03", url: "https://board.example/3" } };
  const reinstated = compareArchive(query, [item], "2026-11-04", first);
  assert.equal(reinstated.alerts.length, 3);
  assert.equal(reinstated.alerts[0].kind === "deadline" && reinstated.alerts[0].issuerOrder, "2026-11-03");
  const legacy = structuredClone(reinstated);
  for (const row of [...legacy.history, ...legacy.alerts]) if (row.kind === "deadline") delete row.issuerOrder;
  const retained = readWatches(JSON.stringify([legacy]))[0];
  assert.equal(compareArchive(query, [item], "2026-11-04", retained).alerts.length, 3);
});

test("generic captions cannot identify issuer orders across documents or silently advance the deadline", () => {
  const item = edition(0);
  const lot = item.lots[1];
  const a = "2026-11-05T15:00", b = "2026-11-12T15:00";
  lot.deadline = a;
  let state = compareArchive(query, [item], "2026-10-01");
  for (const [index, to] of [b, a, b].entries()) {
    lot.changes.push({ from: lot.deadline!, to, evidence: { label: "Corrigendum", url: "https://issuer.example/" + index } });
    lot.deadline = to;
    state = compareArchive(query, [item], "2026-10-04", state);
    assert.equal(state.alerts.length, Math.min(index + 1, 2));
    assert.equal(state.history.length, state.alerts.length);
    assert.equal(!!state.unresolved, index === 2);
  }
  assert.equal(state.baseline[0].deadline, a);
  state = readWatches(JSON.stringify([state]))[0];
  const last = lot.changes[2];
  last.evidence.url = lot.changes[0].evidence.url;
  const conflict = compareArchive(query, [item], "2026-10-05", state);
  assert.equal(conflict.unresolved, true);
  assert.equal(conflict.baseline[0].deadline, a);
  lot.deadline = a;
  const duplicate = compareArchive(query, [item], "2026-10-05", state);
  assert.equal(duplicate.unresolved, undefined);
  assert.equal(duplicate.alerts.length, 2);
  lot.deadline = b;
  lot.changes.forEach((step, index) => { step.evidence.label = "Revision " + (index + 1); });
  const verified = compareArchive(query, [item], "2026-10-06", state);
  assert.equal(verified.alerts.length, 3);
  assert.equal(verified.baseline[0].deadline, b);
  assert.equal(verified.unresolved, undefined);
  assert.deepEqual(compareArchive(query, [item], "2026-10-06", verified), verified);
});

test("a watch check accepts live pages and refuses an unknown, mixed or stale mode", async t => {
  const other = { ...record, id: "second-record" };
  const read = async (pages: object[]) => {
    let n = 0;
    t.mock.method(globalThis, "fetch", async () => new Response(JSON.stringify(pages[n++]), { headers: { "Content-Type": "application/json" } }));
    try { return await checkArchive(query, new AbortController().signal); } finally { t.mock.restoreAll(); }
  };
  const one = (mode: unknown, extra: object = {}) => ({ mode, items: [record], total: 1, asOf: "2026-12-11", next: null, ...extra });
  assert.ok(await read([one("live")]));
  assert.ok(await read([one("archive")]));
  await assert.rejects(read([one("other")]));
  await assert.rejects(read([one(undefined)]));
  await assert.rejects(read([one("live", { stale: true })]), StaleEdition);
  const first = { ...one("live"), total: 2, next: "page2" };
  const second = { mode: "archive", items: [other], total: 2, asOf: "2026-12-11", next: null };
  assert.ok(await read([first, { ...second, mode: "live" }]));
  await assert.rejects(read([first, second]));
});
