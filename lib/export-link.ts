// The CSV link of the Export menu on the discovery page: the current non-personal filters, or nothing when they cannot be exported.
const keys = ['scope', 'state', 'district', 'city', 'category', 'buyer', 'amended',
  'estimateMin', 'estimateMax', 'emdMin', 'emdMax', 'startFrom', 'startTo', 'closingFrom', 'closingTo', 'issuedFrom', 'issuedTo',
  'estimateUnknown', 'emdUnknown', 'deadline', 'publication', 'documents', 'lotStatus', 'lots', 'trace'];

export function exportHref(params: Record<string, string | undefined>, total: number, saved: boolean) {
  if (params.q?.trim() || saved || total < 1) return undefined;
  const wanted = new URLSearchParams({ format: 'csv' });
  for (const key of keys) if (params[key]) wanted.set(key, params[key]!);
  return '/api/v1/export?' + wanted.toString();
}

// The NDJSON link beside it: the same selection, under the same rules.
export function ndjsonHref(params: Record<string, string | undefined>, total: number, saved: boolean) {
  const href = exportHref(params, total, saved);
  return href && href.replace('/api/v1/export?format=csv', '/api/v1/export?format=ndjson');
}

// The Atom feed link beside it: the same selection, under the same rules.
export function feedHref(params: Record<string, string | undefined>, total: number, saved: boolean) {
  const href = exportHref(params, total, saved);
  return href && href.replace('/api/v1/export?format=csv', '/api/v1/feed?format=atom');
}
