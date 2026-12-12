import publication from '../register/data/public.json' with { type: 'json' };
import sample from '../data/sample.json' with { type: 'json' };
import { activeRegions } from './scope.ts';
import { requireReviewedPublication } from './register-pin.ts';
import { selectRegister, type Register, type SourceCheck } from './register-query.ts';

// Fail closed on additions to the published shape, including nested operator fields.
// This module stays server-side. The page and export share the checked publication.
function checkKeys(value: object, allowed: string[]) {
  if (Object.keys(value).length !== allowed.length || !allowed.every(key => Object.hasOwn(value, key))) {
    throw new Error('Unexpected register field');
  }
}

const count = (value: number) => Number.isSafeInteger(value) && value >= 0;
const delay = (value: number | null) => value === null || (Number.isFinite(value) && value >= 0);
const label = (value: string) => typeof value === 'string' && value.trim() && !/[@\p{Cc}]|https?:|www\./iu.test(value);

// Compare instants across offsets without discarding sub-millisecond precision.
function instant(value: string): number {
  const parts = typeof value === 'string' &&
    /^(\d{4}-\d{2}-\d{2})T(?:[01]\d|2[0-3]):[0-5]\d:[0-5]\d(?:\.(\d{1,6}))?(?:Z|[+-]\d{2}:\d{2})$/.exec(value);
  const millis = Date.parse(value);
  if (!parts || !Number.isFinite(millis) || new Date(parts[1]).toISOString().slice(0, 10) !== parts[1]) {
    throw new Error('Invalid register timestamp');
  }
  return millis * 1000 + Number((parts[2] ?? '').padEnd(6, '0').slice(3));
}

function checkAudit({ audit, freshness, roles }: SourceCheck, asOf: number) {
  if (freshness === 'unmeasured' && audit === null) return;
  if ((freshness !== 'current' && freshness !== 'stale') || !audit) throw new Error('Inconsistent audit status');
  checkKeys(audit, [
    'auditRole', 'sampled', 'from', 'to', 'matched', 'total', 'accessible', 'sourceLagMinutes', 'amendmentLagMinutes',
  ]);
  const from = instant(audit.from), to = instant(audit.to), sampled = instant(audit.sampled);
  if (audit.auditRole !== 'notices' || !roles.includes(audit.auditRole) ||
      from >= to || to > sampled || sampled > asOf ||
      !count(audit.matched) || !count(audit.total) || !audit.total || audit.matched > audit.total ||
      (audit.accessible !== null && !count(audit.accessible)) ||
      !delay(audit.sourceLagMinutes) || !delay(audit.amendmentLagMinutes)) {
    throw new Error('Invalid notice audit');
  }
}

export function checkPublication(snapshot: Register): Register {
  checkKeys(snapshot, [
    'schema', 'mode', 'revision', 'asOf', 'sourceCount', 'buyerCount', 'authorityCount', 'recordCount', 'rows', 'regions',
  ]);
  const asOf = instant(snapshot.asOf);
  const result = selectRegister(snapshot);
  if (snapshot.schema !== 1 || snapshot.mode !== 'offline' || !label(snapshot.revision) ||
      result.sourceCount !== snapshot.sourceCount || result.authorityCount !== snapshot.authorityCount ||
      result.buyerCount !== snapshot.buyerCount || result.recordCount !== snapshot.recordCount) {
    throw new Error('Inconsistent register snapshot');
  }
  for (const area of result.regions) {
    checkKeys(area, ['state', 'kind', 'status', 'sourceCount']);
    if (!['state', 'ut'].includes(area.kind) ||
        !['empty', 'mixed', 'unverified', 'available', 'unavailable'].includes(area.status) ||
        !activeRegions.some(r => r.label === area.state && r.kind === area.kind) ||
        area.sourceCount !== selectRegister(result, { state: area.state }).sourceCount) {
      throw new Error('Unverified register jurisdiction');
    }
  }
  for (const row of result.rows) {
    checkKeys(row, [
      'sourceId', 'source', 'state', 'buyerId', 'buyer', 'authorityId', 'roles', 'stage', 'permission', 'official',
      'checkScope', 'lastAttempt', 'lastSuccess', 'result', 'httpStatus', 'gaps', 'retainedCount', 'records',
      'freshness', 'audit',
    ]);
    if (![row.sourceId, row.source, row.buyerId, row.buyer].every(label) ||
        (row.authorityId !== null && !label(row.authorityId)) ||
        !Array.isArray(row.gaps) || !row.gaps.every(label) ||
        !Array.isArray(row.roles) || !row.roles.every(role =>
          ['notices', 'awards', 'amendments', 'documents', 'archive'].includes(role)) ||
        !['candidate', 'archive', 'active', 'unavailable'].includes(row.stage) ||
        !['unreviewed', 'link-only', 'mirror'].includes(row.permission) ||
        !['listing', 'sample'].includes(row.checkScope) || !['failed', 'success', 'unknown'].includes(row.result) ||
        !result.regions.some(r => r.state === row.state) ||
        (row.lastAttempt !== null && instant(row.lastAttempt) > asOf) ||
        (row.lastSuccess !== null && instant(row.lastSuccess) > asOf) ||
        (row.httpStatus !== null && !count(row.httpStatus)) ||
        (row.retainedCount !== null && (!count(row.retainedCount) || row.checkScope !== 'listing'))) {
      throw new Error('Inconsistent source scope');
    }
    checkAudit(row, asOf);
    const invitations = row.records.map(record => {
      checkKeys(record, ['id', 'reference', 'checked']);
      const tender = sample.find(r => r.id === record.id);
      if (!tender || tender.buyer !== row.buyer || tender.checked !== record.checked ||
          tender.reference !== record.reference) throw new Error('Unmatched public invitation');
      return tender;
    });
    if (row.official !== null) {
      const target = new URL(row.official);
      if (target.protocol !== 'https:' || target.username || target.password || target.port ||
          !invitations.length || !invitations.every(r => r.source === row.official)) {
        throw new Error('Unverified issuer link');
      }
    }
  }
  return result;
}

export function reviewedRegister(snapshot: Register) {
  requireReviewedPublication(snapshot);
  return checkPublication(snapshot);
}

export const register = reviewedRegister(publication as Register);
