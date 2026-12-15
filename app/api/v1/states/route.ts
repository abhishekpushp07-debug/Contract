import { current, QueryError } from '../../../../lib/search.ts';
import { stateCounts } from '../../../../lib/reuse.ts';
import { problem, reply } from '../../../../lib/response.ts';

export function GET(request: Request) {
  // One edition answers the whole request.
  const { search, edition } = current();
  try {
    if (new URL(request.url).searchParams.size) throw new QueryError('Unexpected or repeated search parameter');
    return reply(request, stateCounts(search), false, edition);
  } catch (error) {
    if (error instanceof QueryError) return problem(400, error.message, edition);
    throw error;
  }
}
