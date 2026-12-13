import { findTender } from '@/lib/search';
import { tenderDetail } from '@/lib/notices';
import { problem, reply } from '@/lib/response';

export async function GET(request: Request, context: {params: Promise<{ id: string }>}) {
  const { id } = await context.params;
  const query = new URL(request.url).searchParams;
  const lots = query.getAll('lot');
  if (lots.length > 1 || lots.some(lot => !lot.trim() || lot.length > 128 || /\p{Cc}/u.test(lot))) {
    return problem(400, 'Supply one nonempty lot identifier');
  }
  const tender = findTender(id);
  if (!tender) return problem(404, 'Unknown tender in this archive');
  // Keep the original complete invitation representation for existing clients.
  if (!lots.length) return reply(request, tender);
  const detail = tenderDetail(tender, lots[0]);
  return detail ? reply(request, detail) : problem(404, 'Unknown lot in this invitation');
}
