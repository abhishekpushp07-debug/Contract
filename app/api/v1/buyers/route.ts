import { parseBuyerQuery, searchBuyers, QueryError } from '@/lib/search';
import { problem, reply } from '@/lib/response';

export function GET(request: Request) {
  try {
    const query = parseBuyerQuery(new URL(request.url).searchParams);
    return reply(request, searchBuyers(query), !!query.q);
  } catch (error) {
    if (error instanceof QueryError) return problem(400, error.message);
    throw error;
  }
}
