import records from '../sources/data/traces.json' with {type: 'json'};
import type { SourceTrace, Tender } from './catalogue.ts';

const byId = new Map<string, SourceTrace>(Object.entries(records));

// The archive can be replaced independently of these hand-checked citations.
// An ID alone must never attach an older notice's instructions or corrections.
export function sourceTraceFor(tender: Tender): SourceTrace | undefined {
  const trace = byId.get(tender.id);
  if (!trace || tender.reference !== trace.reference || tender.source !== trace.noticeUrl ||
      (tender.issued && tender.issued !== trace.issuedOn)) return;
  const issuer = new URL(tender.source);
  const links = [trace.noticeUrl, trace.instructionsUrl, trace.amendmentUrl, ...trace.changes.map(c => c.url)];
  for (const link of links) {
    const url = new URL(link);
    if (url.protocol !== 'https:' || url.origin !== issuer.origin || url.username || url.password) return;
  }
  const document = trace.instructionsUrl.split('#')[0];
  if (!tender.lots.length || !tender.lots.every(lot =>
    lot.evidence.some(file => file.url.split('#')[0] === document))) return;
  const changes = tender.lots.flatMap(lot => lot.changes.map(change => ({
    lot: lot.id, from: change.from, to: change.to, url: change.evidence.url
  })));
  if (changes.length !== trace.changes.length || changes.some((row, i) => {
    const citation = trace.changes[i];
    return row.lot !== citation.lot || row.from !== citation.from ||
      row.to !== citation.to || row.url !== citation.url;
  })) return;
  return trace;
}
