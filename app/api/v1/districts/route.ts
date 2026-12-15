import { current, QueryError } from '../../../../lib/search.ts';
import { districtCounts } from '../../../../lib/reuse.ts';
import { problem, reply } from '../../../../lib/response.ts';

export function GET(request: Request) {
  // One edition answers the whole request.
  const { search, edition } = current();
  try {
    const params = new URL(request.url).searchParams;
    const state = params.get('state')?.trim();
    if (!state || params.size !== 1 || params.getAll('state').length !== 1) {
      throw new QueryError('Unexpected or repeated search parameter');
    }
    return reply(request, districtCounts(search, state), false, edition);
  } catch (error) {
    if (error instanceof QueryError) return problem(400, error.message, edition);
    throw error;
  }
}
