import { current } from '../../../../../../lib/search.ts';
import { sourceTraceFor } from '../../../../../../lib/source-trace.ts';
import { problem, reply } from '../../../../../../lib/response.ts';

export async function GET(request: Request, context: {params: Promise<{ id: string }>}) {
  const { findTender, edition } = current();
  const { id } = await context.params;
  const tender = findTender(id);
  const trace = tender && sourceTraceFor(tender);
  if (!trace) return problem(404, 'No archived instructions for this invitation', edition);
  return reply(request, trace, false, edition);
}
