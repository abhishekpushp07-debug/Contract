import records from '../sources/data/traces.json' with {type: 'json'};
import originals from '../sources/data/originals.json' with {type: 'json'};
import type { SourceTrace, Tender } from './catalogue.ts';

const byId = new Map<string, SourceTrace>(Object.entries(records));
const originalsById = new Map(Object.entries(originals));

// The archive can be replaced independently of these hand-checked citations.
// An ID alone must never attach an older notice's instructions or corrections.
export function sourceTraceFor(tender: Tender): SourceTrace | undefined {
  const trace = byId.get(tender.id);
  const original = originalsById.get(tender.id);
  if (!trace || !original || tender.reference !== trace.reference || tender.source !== trace.noticeUrl ||
      (tender.issued !== undefined && tender.issued !== trace.issuedOn)) return;
  const issuer = new URL(tender.source);
  const links = [trace.noticeUrl, trace.instructionsUrl, trace.amendmentUrl, ...trace.changes.map(c => c.url)];
  for (const link of links) {
    const url = new URL(link);
    if (url.protocol !== 'https:' || url.origin !== issuer.origin || url.username || url.password) return;
  }
  const document = original.originalUrl.split('#')[0];
  if (trace.instructionsUrl !== document + '#page=' + original.instructionsPage) return;
  const remaining = new Set(original.lots);
  if (remaining.size !== original.lots.length || tender.lots.length !== remaining.size) return;
  let position = 0;
  for (const lot of tender.lots) {
    if (!remaining.delete(lot.id) || lot.status !== undefined ||
        lot.evidence[0]?.url !== original.originalUrl) return;
    let deadline = original.submissionIST;
    for (const change of lot.changes) {
      const citation = trace.changes[position++];
      if (!citation || citation.lot !== lot.id || change.from !== deadline ||
          change.from !== citation.from || change.to !== citation.to ||
          change.evidence.url !== citation.url) return;
      deadline = change.to;
    }
    if (lot.deadline !== deadline) return;
  }
  if (position !== trace.changes.length) return;
  return trace;
}
