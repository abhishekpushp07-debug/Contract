import { correction, lotPath } from './cards.ts';
import type { Tender } from './catalogue.ts';
import { sourceTraceFor } from './source-trace.ts';

// Public directory entry state-br. Keep the rest of the directory out of the
// detail bundle. This is an open listing, never a tender-specific transaction.
const biharListing = 'https://eproc2.bihar.gov.in/EPSV2Web/openarea/tenderListingPage.action';

function filename(url: string) {
  const name = new URL(url).pathname.split('/').at(-1);
  if (!name || !/\.(pdf|xlsx?|docx?|zip|csv|dwg|rar|7z)$/i.test(name)) return null;
  try {
    const decoded = decodeURIComponent(name);
    return /[\p{Cc}\p{Cf}\/\\]/u.test(decoded) ? null : decoded;
  } catch {
    return null;
  }
}

/** Use the complete invitation to check a trace before projecting one lot. */
export function lotDetail(tender: Tender, lotId: string) {
  const lot = tender.lots.find(item => item.id === lotId);
  if (!lot) return;
  const trace = sourceTraceFor(tender);
  const bihar = trace?.destination === 'Bihar eProc2' &&
    tender.buyer === 'Bihar State Building Construction Corporation Ltd.';
  const documents = [...lot.evidence, ...(lot.submissionStartEvidence ? [lot.submissionStartEvidence] : [])]
    .map(({label, url, note}) => ({
      label, url, note, filename: filename(url), access: 'source-only' as const
    }));
  // No mirrors, signed download URLs, or grants are served by this archive.
  const deadlineStatus = lot.status ?? (correction(lot) === null ? 'conflict' : lot.deadline ? 'recorded' : 'unknown');
  return {
    permalink: lotPath(tender.id, lot.id), deadlineStatus, documents,
    timeZone: lot.timeZone ?? (trace ? 'IST' as const : null),
    biddingRoute: bihar ? {
      destination: trace.destination, listingUrl: biharListing, instructionsUrl: trace.instructionsUrl,
      transactionUrl: null, scope: 'listing' as const
    } : null,
    boq: bihar && !documents.some(d => /\bBOQ\b/i.test(d.label)) ? {
      status: 'unverified' as const, url: null,
      reason: 'The notice mentions a quantity statement. The archive has no verified BOQ file for this lot.'
    } : null
  };
}

export function tenderDetail(tender: Tender, selected: string) {
  const lots = tender.lots.filter(lot => lot.id === selected);
  if (!lots.length) return;
  return {
    ...tender, mode: 'archive' as const, matchedLotId: selected,
    lots: lots.map(lot => ({ ...lot, detail: lotDetail(tender, lot.id)! }))
  };
}
