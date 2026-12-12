import { parsePortalQuery, PortalQueryError, searchPortals } from '../../../../lib/portals.ts';
import { problem, reply } from '../../../../lib/response.ts';

export function GET(request: Request) {
  try {
    const query = parsePortalQuery(new URL(request.url).searchParams);
    return reply(request, searchPortals(query), !!query.q);
  } catch (error) {
    if (error instanceof PortalQueryError) return problem(400, error.message);
    throw error;
  }
}
