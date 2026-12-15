import { register } from 'node:module';

// Register the component loader once, then hand back server-rendered HTML for the site's own components.
register('./tsx-hooks.mjs', import.meta.url);
const { renderToStaticMarkup, renderToString } = await import('react-dom/server');
const React = await import('react');
const { default: Discovery, Status, AboutSummary } = await import('../../app/discovery.tsx');
const { default: Directory, DirectoryNote } = await import('../../app/portals/directory.tsx');

export const discover = (props: Record<string, unknown>) => renderToStaticMarkup(React.createElement(Discovery as never, props as never));
export const note = (live: boolean) => renderToStaticMarkup(React.createElement(DirectoryNote as never, { live, asOf: '2026-12-12' } as never));
export const portals = (live: boolean) => renderToStaticMarkup(React.createElement(Directory as never, { live } as never));
// Visible text only: tags removed, entities decoded, spaces collapsed.
export const text = (html: string) => html.replace(/<[^>]*>/g, ' ').replace(/&#x27;/g, "'").replace(/&amp;/g, '&').replace(/&quot;/g, '"')
  .replace(/\s+/g, ' ');
export const status = (props: Record<string, unknown>) => renderToStaticMarkup(React.createElement(Status as never, props as never));
export const about = (props: Record<string, unknown>) => renderToStaticMarkup(React.createElement(AboutSummary as never, props as never));

// Render any exported component inside the live (or archive) wording context.
const { LiveContext } = await import('../../app/live-context.ts');
const modules = {
  records: await import('../../app/records.tsx'),
  watches: await import('../../app/watch-panel.tsx'),
  filters: await import('../../app/advanced-filters.tsx'),
  coverage: await import('../../app/coverage.tsx'),
};
export function within(live: boolean, module: keyof typeof modules, name: string, props: Record<string, unknown>) {
  const Component = (modules[module] as Record<string, unknown>)[name] ?? (modules[module] as { default: unknown }).default;
  return renderToStaticMarkup(React.createElement(LiveContext.Provider, { value: live },
    React.createElement(Component as never, props as never)));
}

// renderToString keeps the text-node separators that hydration sees, so a changed text run shows up.
const asString = (live: boolean, module: keyof typeof modules, name: string, props: Record<string, unknown>) => {
  const Component = (modules[module] as Record<string, unknown>)[name] ?? (modules[module] as { default: unknown }).default;
  return renderToString(React.createElement(LiveContext.Provider, { value: live }, React.createElement(Component as never, props as never)));
};
// Every archive-mode page the fixture from 8e93efd covers, rendered the way a visitor first sees it.
export async function archivePages() {
  const { search, statePaths, coverage } = await import('../../lib/search.ts');
  const initial = search({});
  return {
    discovery: renderToString(React.createElement(Discovery as never, { initial, statePaths } as never)),
    directory: renderToString(React.createElement(Directory as never, {} as never)),
    detail: asString(false, 'records', 'TenderDetail', { tender: initial.items[0], lotId: '', onLot() {}, onBuyer() {}, saved: false, onSave() {} }),
    coverageChecking: asString(false, 'coverage', 'default', { records: coverage.records, asOf: coverage.asOf }),
    filters: asString(false, 'filters', 'default', { initial: {}, hasSubmissionStarts: false, onApply() {} }),
    watches: asString(false, 'watches', 'WatchPanel', { criteria: {}, items: [], inSaved: false }),
    coverageLoaded: asString(false, 'coverage', 'default', { records: coverage.records, asOf: coverage.asOf, preload: coverage }),
  };
}
