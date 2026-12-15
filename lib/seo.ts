import type { MetadataRoute } from 'next';
import { current } from './search.ts';
import { worksitePath } from './cards.ts';
import { site } from './site.ts';

/** robots.txt: closed by default; when indexable, open except the API, with the sitemap named only when the origin is known. */
export function rules(): MetadataRoute.Robots {
  const { url, indexable } = site();
  if (!indexable) return { rules: { userAgent: '*', disallow: '/' } };
  return { rules: { userAgent: '*', allow: '/', disallow: '/api/' }, ...(url && { sitemap: url + '/sitemap.xml' }) };
}

export const limit = 50_000;

/** sitemap: home, state pages and district pages, absolute. Individual tenders close daily and are not listed. */
export function entries(): MetadataRoute.Sitemap {
  const { url, indexable } = site();
  if (!indexable || !url) return [];
  const { statePaths, search, coverage } = current();
  const lastModified = coverage.asOf;
  const paths = ['/', ...Object.values(statePaths)];
  for (const { state, district } of search({}).districts) {
    const path = worksitePath(statePaths, { state, district });
    if (path) paths.push(path);
  }
  return [...new Set(paths)].slice(0, limit).map(path => ({ url: url + path, lastModified }));
}
