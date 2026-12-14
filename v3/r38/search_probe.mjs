// R38 offline cross-check: run synthetic rows through the archive website's own search library (no server, no network).
const { makeCatalogue, parseQuery } = await import(new URL("../../lib/search.ts", import.meta.url).href);
const { rows, asOf, queries } = JSON.parse(process.argv[2]);
const { search } = makeCatalogue(rows, asOf);
const out = {};
for (const q of queries) {
  const r = search(parseQuery(new URLSearchParams(q)));
  out[q] = r.items.map(t => [t.id, t.matchedLotId ?? null]);
}
console.log(JSON.stringify(out));
