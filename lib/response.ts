import { createHash } from 'node:crypto';

export function reply(request: Request, data: unknown, personal = false) {
  const body = JSON.stringify(data);
  const tag = '"' + createHash('sha256').update(body).digest('base64url') + '"';
  const headers = new Headers({
    'Content-Type': 'application/json; charset=utf-8',
    'Cache-Control': personal ? 'private, no-store' : 'public, max-age=0, must-revalidate',
    ETag: tag,
  });
  if (!personal && request.headers.get('If-None-Match')?.split(',').some(t => t.trim() === tag)) {
    return new Response(null, { status: 304, headers });
  }
  return new Response(body, { headers });
}

export function problem(status: number, error: string) {
  return Response.json({ error }, {status, headers: {'Cache-Control': 'no-store'}});
}
