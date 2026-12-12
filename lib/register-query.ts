export type SourceCheck = {
  sourceId: string; source: string; state: string;
  buyerId: string; buyer: string; authorityId: string | null;
  roles: string[]; stage: 'candidate' | 'archive' | 'active' | 'unavailable';
  permission: 'unreviewed' | 'link-only' | 'mirror'; official: string | null;
  checkScope: 'listing' | 'sample'; lastAttempt: string | null; lastSuccess: string | null;
  result: 'failed' | 'success' | 'unknown'; httpStatus: number | null;
  gaps: string[]; retainedCount: number | null;
  records: { id: string; reference: string; checked: string }[];
  freshness: 'stale' | 'current' | 'unmeasured';
  audit: {
    auditRole: 'notices'; sampled: string; from: string; to: string; matched: number; total: number;
    accessible: number | null; sourceLagMinutes: number | null; amendmentLagMinutes: number | null;
  } | null;
};

export type Register = {
  schema: 1; mode: 'offline'; revision: string; asOf: string;
  sourceCount: number; buyerCount: number; authorityCount: number | null; recordCount: number;
  regions: {
    state: string; kind: 'state' | 'ut'; sourceCount: number;
    status: 'empty' | 'mixed' | 'unverified' | 'available' | 'unavailable';
  }[];
  rows: SourceCheck[];
};

const limits = { state: 100, buyer: 256, revision: 128 };
type Query = Partial<Record<keyof typeof limits, string>>;
export class RegisterQueryError extends Error {}
export class MissingRevision extends RegisterQueryError {}

export function parseRegisterQuery(register: Register, params: URLSearchParams): Query {
  const query: Query = {};
  for (const [key, raw] of params) {
    if (!Object.hasOwn(limits, key) || Object.hasOwn(query, key)) {
      throw new RegisterQueryError('Unexpected or repeated register parameter');
    }
    const field = key as keyof typeof limits;
    if (raw.length > limits[field] || /\p{Cc}/u.test(raw)) {
      throw new RegisterQueryError('Invalid ' + field);
    }
    query[field] = raw.trim();
  }
  if (query.revision !== undefined && query.revision !== register.revision) {
    throw new MissingRevision('This register revision is unavailable');
  }
  const state = query.state?.toLowerCase();
  if (state) {
    query.state = register.regions.find(r => r.state.toLowerCase() === state)?.state ?? query.state;
  }
  return query;
}

export function registerPath({ state, buyer, revision }: Query, download = false) {
  const params = new URLSearchParams();
  if (state) params.set('state', state);
  if (buyer) params.set('buyer', buyer);
  if (revision) params.set('revision', revision);
  return (download ? '/api/v1/coverage/register' : '/coverage') + (params.size ? '?' + params : '');
}

export function selectRegister(register: Register, { state, buyer }: Query = {}): Register {
  const rows = register.rows.filter(row => (!state || state === row.state) &&
    (!buyer || buyer === row.buyerId || buyer === row.buyer));
  return {
    schema: register.schema, mode: register.mode, revision: register.revision, asOf: register.asOf,
    sourceCount: new Set(rows.map(r => r.sourceId)).size,
    buyerCount: new Set(rows.map(r => r.buyerId)).size,
    authorityCount: rows.length && rows.every(r => r.authorityId) ? new Set(rows.map(r => r.authorityId)).size : null,
    recordCount: new Set(rows.flatMap(r => r.records.map(record => record.id))).size,
    // A jurisdiction-wide status could misrepresent a single office.
    regions: buyer ? [] : register.regions.filter(r => !state || state === r.state),
    rows,
  };
}
