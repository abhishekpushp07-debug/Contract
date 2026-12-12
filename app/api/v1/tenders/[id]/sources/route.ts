import { findTender } from '@/lib/search';
import { sourceTraceFor } from '@/lib/source-trace';
import { problem, reply } from '@/lib/response';

export async function GET(request: Request, context: {params: Promise<{ id: string }>}) {
  const { id } = await context.params;
  const tender = findTender(id);
  const trace = tender && sourceTraceFor(tender);
  if (!trace) return problem(404, 'No archived instructions for this invitation');
  return reply(request, trace);
}
