// Run against approved local archives only. This is a regression test on known queries.
import { readFileSync } from 'node:fs';
import { search } from '../lib/search.ts';

if (process.env.CONTRACT_ARCHIVE !== 'local' || !process.argv[2]) {
  throw new Error('Set CONTRACT_ARCHIVE=local and supply the path to the reference JSON.');
}
const checks = JSON.parse(readFileSync(process.argv[2], 'utf8'));
let hits = 0;
for (const { query, ref, links, case: id } of checks) {
  const result = search({q:query}).items.slice(0, 5);
  const rank = result.findIndex(t => t.reference === ref && links.length > 0 &&
    links.every(expected => t.lots.some(l => l.evidence.some(e => e.url.split('#')[0] === expected))));
  if (rank >= 0) hits++;
  console.log(id, rank >= 0 ? 'Matched at rank ' + (rank + 1) : 'Miss');
}
console.log('Known-query regressions with matching document URLs:', hits, '/', checks.length);
process.exitCode = hits < checks.length ? 1 : 0;
