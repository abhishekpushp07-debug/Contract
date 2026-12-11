import { findTender } from '@/lib/search';
import { problem, reply } from '@/lib/response';

export async function GET(request: Request, context: {params: Promise<{ id: string }>}) {
  const { id } = await context.params;
  const tender = findTender(id);
  return tender ? reply(request, tender) : problem(404, 'Unknown tender in this archive');
}
