// L11.07: the site's name, canonical origin and indexing come from settings, read when asked (on the server, at request
// time), never baked at build. Nothing about the brand or host is hard-coded beyond these defaults.
export type Site = { name: string; url?: string; indexable: boolean };

const LOOPBACK = /^(localhost|127(?:\.\d{1,3}){3}|\[::1\])$/i;

function nameOf(value: string | undefined) {
  const text = value?.trim();
  return text && text.length <= 40 && !/\p{Cc}/u.test(text) ? text : 'contract';
}

/** An absolute https://host[:port] (http only for a loopback host), no path beyond "/", query, fragment or credentials. */
export function originOf(value: string | undefined) {
  const text = value?.trim();
  if (!text || /\p{Cc}/u.test(text) || /[?#]/.test(text)) return;
  let url: URL;
  try { url = new URL(text); } catch { return; }
  if (url.username || url.password || (url.pathname !== '/' && url.pathname !== '') || url.search || url.hash) return;
  if (!/^https?:\/\/[^/]+\/?$/i.test(text)) return;
  const loopback = LOOPBACK.test(url.hostname);
  if (url.protocol === 'http:' ? !loopback : url.protocol !== 'https:') return;
  return url.protocol + '//' + url.host;
}

export function readSite(env: Record<string, string | undefined> = process.env): Site {
  const url = originOf(env.CONTRACT_SITE_URL);
  return { name: nameOf(env.CONTRACT_SITE_NAME), ...(url && { url }), indexable: env.CONTRACT_INDEXABLE === '1' };
}

let cached: { key: string; site: Site } | undefined;
/** The current settings. Cheap: re-read only when the three variables change. */
export function site(): Site {
  const key = JSON.stringify([process.env.CONTRACT_SITE_NAME, process.env.CONTRACT_SITE_URL, process.env.CONTRACT_INDEXABLE]);
  if (cached?.key !== key) cached = { key, site: readSite() };
  return cached.site;
}
/** Test hook: forget what was read. */
export function resetSite() { cached = undefined; }
