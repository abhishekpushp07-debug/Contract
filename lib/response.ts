import { createHash } from 'node:crypto';
import type { Edition } from './search.ts';

// Live mode names the edition behind each answer. Sample and local builds add no headers.
const labels = (edition?: Edition): Record<string, string> => edition ? {
  'X-Edition': edition.digest,
  'X-Edition-Source': edition.source,
  'X-Edition-Refresh': edition.stale ? 'stale' : edition.refreshFailed ? 'failed' : 'ok',
} : {};

// Every read may be used from any web page (L11.03): the site sets no cookie and reads no credential, so a
// cross-origin page learns nothing it could not fetch itself. A batch by ids or a text search stays private,
// no-store: it is not cached or revalidated anywhere. Credentials are never allowed.
const open = (): Record<string, string> => ({
  'Access-Control-Allow-Origin': '*',
  'Access-Control-Expose-Headers': 'ETag, X-Edition, X-Edition-Source, X-Edition-Refresh',
});

/** One public answer: ETag from the body, 304 on a match, CORS and edition labels. Used by JSON and by downloads. */
export function send(request: Request, body: string, type: string, personal: boolean, edition?: Edition, extra: Record<string, string> = {}) {
  const tag = '"' + createHash('sha256').update(body).digest('base64url') + '"';
  const headers = new Headers({
    'Content-Type': type,
    'Cache-Control': personal ? 'private, no-store' : 'public, max-age=0, must-revalidate',
    ETag: tag,
    ...open(),
    ...labels(edition),
    ...extra,
  });
  if (!personal && request.headers.get('If-None-Match')?.split(',').some(t => t.trim() === tag)) {
    return new Response(null, { status: 304, headers });
  }
  return new Response(body, { headers });
}

export const reply = (request: Request, data: unknown, personal = false, edition?: Edition) =>
  send(request, JSON.stringify(data), 'application/json; charset=utf-8', personal, edition);

// Errors are readable cross-origin, like every read.
export function problem(status: number, error: string, edition?: Edition) {
  return Response.json({ error }, {status, headers: {'Cache-Control': 'no-store', 'Access-Control-Allow-Origin': '*', ...labels(edition)}});
}
