import { createHash } from 'node:crypto';
import type { Edition } from './search.ts';

// Live mode names the edition behind each answer. Sample and local builds add no headers.
const labels = (edition?: Edition): Record<string, string> => edition ? {
  'X-Edition': edition.digest,
  'X-Edition-Source': edition.source,
  'X-Edition-Refresh': edition.stale ? 'stale' : edition.refreshFailed ? 'failed' : 'ok',
} : {};

export function reply(request: Request, data: unknown, personal = false, edition?: Edition) {
  const body = JSON.stringify(data);
  const tag = '"' + createHash('sha256').update(body).digest('base64url') + '"';
  const headers = new Headers({
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': personal ? 'private, no-store' : 'public, max-age=0, must-revalidate',
    ETag: tag,
    ...labels(edition),
  });
  if (!personal && request.headers.get('If-None-Match')?.split(',').some(t => t.trim() === tag)) {
    return new Response(null, { status: 304, headers });
  }
  return new Response(body, { headers });
}

export function problem(status: number, error: string, edition?: Edition) {
  return Response.json({ error }, {status, headers: {'Cache-Control': 'no-store', ...labels(edition)}});
}
