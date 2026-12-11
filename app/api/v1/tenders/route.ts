import { parseQuery, search, QueryError } from '@/lib/search';
import { problem, reply } from '@/lib/response';

export function GET(request: Request) {
  try {
    const query = parseQuery(new URL(request.url).searchParams);
    return reply(request, search(query), !!query.ids || !!query.q);
  } catch (error) {
    if (error instanceof QueryError) return problem(400, error.message);
    throw error;
  }
}
