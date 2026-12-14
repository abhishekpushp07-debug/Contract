import { current, parseQuery, QueryError } from '../../../../lib/search.ts';
import { problem, reply } from '../../../../lib/response.ts';

export function GET(request: Request) {
  // Answer from one edition, even if a newer one is published during the request.
  const { search, edition } = current();
  try {
    const query = parseQuery(new URL(request.url).searchParams);
    return reply(request, search(query), !!query.ids || !!query.q, edition);
  } catch (error) {
    if (error instanceof QueryError) return problem(400, error.message, edition);
    throw error;
  }
}
