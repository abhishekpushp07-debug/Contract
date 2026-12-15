import { current, QueryError } from '../../../../lib/search.ts';
import { problem, send } from '../../../../lib/response.ts';
import { attribution, publicOrigin } from '../../../../lib/export.ts';
import { feedTenders, feedTitle, feedUpdated, parseFeed, renderAtom } from '../../../../lib/feed.ts';

export function GET(request: Request) {
  const { search, edition } = current();
  try {
    const { query, canonical } = parseFeed(new URL(request.url).searchParams);
    const { tenders, asOf } = feedTenders(search, query);
    const rest = canonical.slice('atom?'.length);
    const body = renderAtom(tenders, {
      origin: publicOrigin(request), selfPath: '/api/v1/feed?format=atom' + (rest && '&' + rest), title: feedTitle(query),
      updated: feedUpdated(tenders, asOf, edition?.generatedAt), id: 'urn:contract:feed:' + canonical,
    });
    return send(request, body, 'application/atom+xml; charset=utf-8', false, edition, { 'X-Attribution': attribution });
  } catch (error) {
    if (error instanceof QueryError) return problem(400, error.message, edition);
    throw error;
  }
}
