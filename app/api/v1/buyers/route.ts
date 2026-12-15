import { current, parseBuyerQuery, QueryError } from '../../../../lib/search.ts';
import { problem, reply } from '../../../../lib/response.ts';

export function GET(request: Request) {
  const { searchBuyers, edition } = current();
  try {
    const query = parseBuyerQuery(new URL(request.url).searchParams);
    return reply(request, searchBuyers(query), !!query.q, edition);
  } catch (error) {
    if (error instanceof QueryError) return problem(400, error.message, edition);
    throw error;
  }
}
