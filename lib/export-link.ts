// The Download CSV link of the discovery page: the current non-personal filters, or nothing when they cannot be exported.
const keys = ['scope', 'state', 'district', 'city', 'category', 'buyer', 'amended',
  'estimateMin', 'estimateMax', 'emdMin', 'emdMax', 'startFrom', 'startTo', 'closingFrom', 'closingTo', 'issuedFrom', 'issuedTo',
  'estimateUnknown', 'emdUnknown', 'deadline', 'publication', 'documents', 'lotStatus', 'lots', 'trace'];

export function exportHref(params: Record<string, string | undefined>, total: number, saved: boolean) {
  if (params.q?.trim() || saved || total < 1) return undefined;
  const wanted = new URLSearchParams({ format: 'csv' });
  for (const key of keys) if (params[key]) wanted.set(key, params[key]!);
  return '/api/v1/export?' + wanted.toString();
}
