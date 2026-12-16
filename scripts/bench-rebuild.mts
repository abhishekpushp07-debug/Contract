// L11.11 benchmark: node --experimental-strip-types scripts/bench-rebuild.mts [count] [--prof]
// Times a synthetic live-size edition: first publish, the rebuild when one deadline passes, and two searches.
import { performance } from 'node:perf_hooks';
import { syntheticRecords } from '../tests/support/synthetic-edition.mts';
import { publish, openLots, newMemo } from '../lib/search.ts';

const count = Number(process.argv[2]) || 21_000;
const ms = (t: number) => Math.round(t * 10) / 10;
const time = <T,>(f: () => T): [T, number] => { const t = performance.now(); const r = f(); return [r, ms(performance.now() - t)]; };
const records = syntheticRecords(count);
const closing = records.flatMap(t => t.lots.map(l => Date.parse(l.deadline! + ':00+05:30'))).sort((a, b) => a - b);
const steps = [0.1, 0.3, 0.5, 0.7].map(f => closing[Math.floor(closing.length * f)]);

// The path current() takes: the memo made with the first publish serves each later rebuild.
const memo = newMemo();
const [, a] = time(() => publish(records, '2026-12-16', 'live', false, memo));
const rebuild = (at: number) => publish(openLots(records, at), '2026-12-16', 'live', false, memo);
const b = steps.map(at => time(() => rebuild(at))[1]);
const fresh = steps.map(at => time(() => publish(openLots(records, at), '2026-12-16', 'live'))[1]);
const [cat] = time(() => rebuild(steps[0]));
const [, plain] = time(() => cat.search({}));
const [, text] = time(() => cat.search({ q: 'boundary wall patna' }));
const [, text2] = time(() => cat.search({ q: 'drain nali' }));
console.log(JSON.stringify({ tenders: count, lots: closing.length, firstPublish: a, rebuildMemo: b, rebuildFresh: fresh,
  searchPlain: plain, searchText: text, searchText2: text2 }));
