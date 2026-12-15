import { current } from '../../../../lib/search.ts';
import { reply } from '../../../../lib/response.ts';

export function GET(request: Request) {
  const { coverage, edition } = current();
  return reply(request, coverage, false, edition);
}
