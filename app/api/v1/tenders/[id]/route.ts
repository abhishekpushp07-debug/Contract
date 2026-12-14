import { current } from '../../../../../lib/search.ts';
import { tenderDetail } from '../../../../../lib/notices.ts';
import { problem, reply } from '../../../../../lib/response.ts';

export async function GET(request: Request, context: {params: Promise<{ id: string }>}) {
  // Fix the edition before awaiting, so one response never mixes editions.
  const { findTender, edition } = current();
  const { id } = await context.params;
  const query = new URL(request.url).searchParams;
  const lots = query.getAll('lot');
  if (lots.length > 1 || lots.some(lot => !lot.trim() || lot.length > 128 || /\p{Cc}/u.test(lot))) {
    return problem(400, 'Supply one nonempty lot identifier', edition);
  }
  const tender = findTender(id);
  if (!tender) return problem(404, 'Unknown tender in this archive', edition);
  // Keep the original complete invitation representation for existing clients.
  if (!lots.length) return reply(request, tender, false, edition);
  const detail = tenderDetail(tender, lots[0]);
  return detail ? reply(request, detail, false, edition) : problem(404, 'Unknown lot in this invitation', edition);
}
