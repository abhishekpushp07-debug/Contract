import { current } from '../../../../../../lib/search.ts';
import { cardHtml, cardOf } from '../../../../../../lib/embed.ts';
import { publicOrigin } from '../../../../../../lib/export.ts';
import { site } from '../../../../../../lib/site.ts';
import { problem, reply, send } from '../../../../../../lib/response.ts';

export async function GET(request: Request, context: {params: Promise<{ id: string }>}) {
  const { findTender, edition } = current();
  const { id } = await context.params;
  const query = new URL(request.url).searchParams;
  const lots = query.getAll('lot');
  if (lots.length > 1 || lots.some(lot => !lot.trim() || lot.length > 128 || /\p{Cc}/u.test(lot))) {
    return problem(400, 'Supply one nonempty lot identifier', edition);
  }
  const formats = query.getAll('format');
  if (formats.length > 1 || (formats.length && formats[0] !== 'json' && formats[0] !== 'html')) {
    return problem(400, 'Choose format json or html', edition);
  }
  const tender = findTender(id);
  if (!tender) return problem(404, 'Unknown tender in this archive', edition);
  const card = cardOf(tender, lots[0], publicOrigin(request));
  if (!card) return problem(404, 'Unknown lot in this invitation', edition);
  if (formats[0] !== 'html') return reply(request, card, false, edition);
  return send(request, cardHtml(card, site().name), 'text/html; charset=utf-8', false, edition, {
    'Content-Security-Policy': "default-src 'none'; style-src 'unsafe-inline'; img-src 'none'",
    'X-Content-Type-Options': 'nosniff',
  });
}
