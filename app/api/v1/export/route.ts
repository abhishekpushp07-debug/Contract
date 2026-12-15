import { current, QueryError } from '../../../../lib/search.ts';
import { problem, send } from '../../../../lib/response.ts';
import { attribution, parseExport, produce, publicOrigin, TooLarge, types, limits } from '../../../../lib/export.ts';

export function GET(request: Request) {
  const { search, edition } = current();
  const url = new URL(request.url);
  try {
    const { format, query, canonical } = parseExport(url.searchParams);
    const made = produce(search, query, canonical, format, publicOrigin(request));
    return send(request, made.body, types[format], false, edition, {
      'Content-Disposition': `attachment; filename="${made.name}"`,
      'X-Row-Count': String(made.count),
      'X-Attribution': attribution,
      'Access-Control-Expose-Headers': 'ETag, X-Edition, X-Edition-Source, X-Edition-Refresh, X-Row-Count, Content-Disposition',
    });
  } catch (error) {
    if (error instanceof QueryError) return problem(400, error.message, edition);
    if (error instanceof TooLarge) return problem(413, `More than ${limits.rows} rows. Narrow the state, district or other filters.`, edition);
    throw error;
  }
}
