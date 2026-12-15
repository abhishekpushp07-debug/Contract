import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync, existsSync } from 'node:fs';

type Json = any; // eslint-disable-line
const read = (path: string): Json => JSON.parse(readFileSync(new URL('../' + path, import.meta.url), 'utf8'));
export const schema: Json = read('public/schema/tender-v1.json');

// A minimal validator: only the keywords tender-v1.json uses.
const keywords = new Set(['$schema', '$id', 'title', 'description', '$defs', 'type', 'required', 'properties', 'additionalProperties', 'items', 'enum', 'const', 'minimum', 'pattern', '$ref']);
function kind(v: unknown) {
  return v === null ? 'null' : Array.isArray(v) ? 'array' : typeof v === 'number' ? (Number.isInteger(v) ? 'integer' : 'number') : typeof v;
}
function validate(s: Json, v: unknown, root: Json, path = '$'): string[] {
  for (const k of Object.keys(s)) if (!keywords.has(k)) throw new Error('schema uses an unsupported keyword: ' + k);
  if (s.$ref) {
    const m = /^#\/\$defs\/(\w+)$/.exec(s.$ref);
    if (!m || !root.$defs?.[m[1]]) throw new Error('bad $ref ' + s.$ref);
    return validate(root.$defs[m[1]], v, root, path);
  }
  const errors: string[] = [];
  if (s.type) {
    const types: string[] = [].concat(s.type);
    const k = kind(v);
    if (!types.some(t => t === k || (t === 'number' && k === 'integer'))) return [`${path}: expected ${types.join('|')}, got ${k}`];
  }
  if ('const' in s && v !== s.const) errors.push(`${path}: not ${JSON.stringify(s.const)}`);
  if (s.enum && !s.enum.includes(v)) errors.push(`${path}: not one of ${s.enum.join(',')}`);
  if (typeof v === 'number' && s.minimum !== undefined && v < s.minimum) errors.push(`${path}: below ${s.minimum}`);
  if (typeof v === 'string' && s.pattern && !new RegExp(s.pattern).test(v)) errors.push(`${path}: does not match ${s.pattern}`);
  if (Array.isArray(v) && s.items) v.forEach((x, i) => errors.push(...validate(s.items, x, root, `${path}[${i}]`)));
  if (v && typeof v === 'object' && !Array.isArray(v)) {
    const o = v as Record<string, unknown>;
    for (const r of s.required ?? []) if (!(r in o)) errors.push(`${path}: missing ${r}`);
    for (const [k, x] of Object.entries(o)) {
      if (s.properties?.[k]) errors.push(...validate(s.properties[k], x, root, `${path}.${k}`));
      else if (s.additionalProperties === false) errors.push(`${path}: unknown property ${k}`);
    }
  }
  return errors;
}
const check = (v: unknown) => validate(schema, v, schema);

const sources = ['data/sample.json', 'tests/fixtures/merged-edition.json', 'tests/fixtures/bihar-edition.json', 'tests/fixtures/gepnic-edition.json']
  .filter(p => existsSync(new URL('../' + p, import.meta.url)));

test('every tender of the sample and the edition fixtures validates', () => {
  assert.ok(sources.length >= 3);
  let n = 0;
  for (const p of sources) {
    const rows: Json[] = read(p);
    assert.ok(rows.length > 0, p);
    for (const t of rows) { n++; assert.deepEqual(check(t), [], p + ' ' + t.id); }
  }
  assert.ok(n >= 18 + 6 + 3);
});

test('the schema documents itself', () => {
  assert.equal(schema.$schema, 'https://json-schema.org/draft/2020-12/schema');
  assert.equal(schema.$id, '/schema/tender-v1.json');
  const walk = (s: Json, path: string) => {
    for (const [k, p] of Object.entries<Json>(s.properties ?? {})) {
      assert.ok(typeof p.description === 'string' && p.description.length > 0 || p.$ref, `${path}.${k} has a description`);
      walk(p.items ?? {}, `${path}.${k}[]`);
    }
  };
  walk(schema, 'tender');
  for (const [name, d] of Object.entries<Json>(schema.$defs)) {
    assert.ok(d.description, name + ' has a description');
    walk(d, name);
  }
});

// The keys of a TypeScript object type, read from the source text (top level of its braces only).
function keysOf(name: string) {
  const src = readFileSync(new URL('../lib/catalogue.ts', import.meta.url), 'utf8').replace(/\/\/.*$/gm, '');
  const start = src.indexOf(`export type ${name} = {`);
  assert.ok(start >= 0, name);
  let depth = 0, i = src.indexOf('{', start), top = '';
  for (; i < src.length; i++) {
    const c = src[i];
    if (c === '{') { depth++; if (depth === 1) continue; }
    if (c === '}') { depth--; if (depth === 0) break; }
    if (depth === 1) top += c;
    else if (c === ' ' || c === '\n') top += ' ';
  }
  const keys: { key: string; optional: boolean }[] = [];
  for (const m of top.matchAll(/(?:^|[;\s])(\w+)(\?)?:/g)) keys.push({ key: m[1], optional: !!m[2] });
  return keys;
}

test('every key of the Tender and Lot types is in the schema, and the schema has no others', () => {
  for (const [name, s] of [['Tender', schema], ['Lot', schema.$defs.lot], ['Evidence', schema.$defs.evidence]] as const) {
    const keys = keysOf(name);
    assert.ok(keys.length >= 4, name);
    assert.deepEqual(Object.keys(s.properties).sort(), keys.map(k => k.key).sort(), name);
    assert.deepEqual([...s.required].sort(), keys.filter(k => !k.optional).map(k => k.key).sort(), name + ' required');
  }
  const policy = keysOf('Tender').find(k => k.key === 'checkPolicy');
  assert.ok(policy);
  assert.deepEqual(Object.keys(schema.$defs.checkPolicy.properties).sort(), ['asOf', 'buyer', 'checked', 'maxAgeMinutes', 'source']);
  assert.deepEqual(Object.keys(schema.$defs.change.properties).sort(), ['evidence', 'from', 'to']);
});

test('records the schema should refuse are refused', () => {
  const t: Json = structuredClone(read('data/sample.json')[0]);
  assert.deepEqual(check(t), []);
  const unknownLotKey = structuredClone(t); unknownLotKey.lots[0].colour = 'red';
  assert.match(check(unknownLotKey).join(), /unknown property colour/);
  const unknownKey = { ...t, extra: 1 };
  assert.match(check(unknownKey).join(), /unknown property extra/);
  const { id: _id, ...noId } = t;
  assert.match(check(noId).join(), /missing id/);
  assert.match(check({ ...t, title: 5 }).join(), /expected string/);
  const noLotTitle = structuredClone(t); delete noLotTitle.lots[0].title;
  assert.match(check(noLotTitle).join(), /missing title/);
  const badStatus = structuredClone(t); badStatus.lots[0].status = 'open';
  assert.match(check(badStatus).join(), /not one of/);
  const negative = structuredClone(t); negative.lots[0].estimate = -1;
  assert.match(check(negative).join(), /below 0/);
  assert.match(check({ ...t, id: 'has space' }).join(), /does not match/);
  assert.match(check([t]).join(), /expected object/);
});
