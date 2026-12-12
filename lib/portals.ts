import directory from '../public/portals.json' with { type: 'json' };

export const emptyPortalQuery = { q: '', area: '', sector: '', group: '' };
export type PortalQuery = typeof emptyPortalQuery;
export type Portal = typeof directory.entries[number];
export class PortalQueryError extends Error {}

const unique = (items: string[]) => [...new Set(items)].sort((a, b) => a.localeCompare(b, 'en'));
const compact = (value: string) => value.normalize('NFKC').toLowerCase().replace(/[^\p{L}\p{M}\p{N}]/gu, '');

export const portalChoices = {
  area: unique(directory.entries.map(p => p.area)),
  sector: unique(directory.entries.flatMap(p => p.tags)),
  group: unique(directory.entries.map(p => p.kind)),
};

// Only the bundled directory supplies destinations. Never construct links from search text.
function host(link: string) {
  const target = new URL(link);
  if (target.protocol !== 'https:' || target.username || target.password || target.port || target.hash) {
    throw new Error('Unsafe directory link');
  }
  return target.hostname;
}

const index = directory.entries.map(entry => {
  host(entry.evidence);
  const fields = [entry.name, host(entry.url), entry.area, entry.kind, ...entry.tags];
  return { entry, text: fields.map(compact).join(' ') };
});

function normalize(query: Partial<PortalQuery>): PortalQuery {
  function choice(key: keyof typeof portalChoices) {
    const value = query[key]?.trim() || '';
    // Preserve unknown labels so obsolete links yield no matches instead of the full list.
    return portalChoices[key].find(option => option.toLowerCase() === value.toLowerCase()) || value;
  }
  return { q: query.q?.trim() || '', area: choice('area'), sector: choice('sector'), group: choice('group') };
}

export function parsePortalQuery(params: URLSearchParams): PortalQuery {
  for (const [key, value] of params) {
    if (!Object.hasOwn(emptyPortalQuery, key) || params.getAll(key).length > 1) {
      throw new PortalQueryError('Unexpected or repeated search parameter');
    }
    if (value.length > (key === 'q' ? 160 : 100) || /\p{Cc}/u.test(value)) {
      throw new PortalQueryError('Invalid ' + key);
    }
  }
  return normalize(Object.fromEntries(params));
}

export function portalPath(query: Partial<PortalQuery>) {
  const values = Object.entries(normalize(query)).filter(([, value]) => value);
  const params = new URLSearchParams(values).toString();
  return '/portals' + (params ? '?' + params : '');
}

export function searchPortals(query: Partial<PortalQuery> = {}) {
  const { q, area, sector, group } = normalize(query);
  const terms = q.split(/\s+/).map(compact).filter(Boolean);
  const items: Portal[] = [];
  if (!q || terms.length) {
    for (const { entry, text } of index) {
      if ((!area || entry.area === area) && (!sector || entry.tags.includes(sector)) &&
          (!group || entry.kind === group) && terms.every(term => text.includes(term))) {
        items.push(entry);
      }
    }
  }
  return { asOf: directory.asOf, total: items.length, items };
}
