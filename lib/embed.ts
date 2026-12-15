import { lotPath, issuerTime, checkedAt, sourceFor, rupees } from './cards.ts';
import { attribution } from './export.ts';
import type { Tender } from './catalogue.ts';

// L11.08: one tender as a small card for other sites. cardOf is data; cardHtml is a static, escaped fragment.
export type Card = {
  id: string; lot: string; title: string; buyer: string; division: string | null; category: string; state: string | null;
  district: string | null; closes: string | null; closesAt: string | null; estimate: string | null; emd: string | null;
  status: string | null; permalink: string; source: string; checked: string | null; attribution: string | null;
};

export function cardOf(tender: Tender, lotId: string | undefined, origin: string): Card | undefined {
  const lot = lotId === undefined ? tender.lots[0] : tender.lots.find(l => l.id === lotId);
  if (!lot) return;
  const fromPin = lot.notes.some(note => note.includes('PIN code'));
  return {
    id: tender.id, lot: lot.id, title: lot.title, buyer: tender.buyer, division: tender.division ?? null, category: tender.category,
    state: lot.state ?? null, district: lot.district ?? null,
    closes: lot.deadline ? issuerTime(lot.deadline, lot.timeZone) : null, closesAt: lot.deadline ?? null,
    estimate: lot.estimate === undefined ? null : rupees(lot.estimate), emd: lot.emd === undefined ? null : rupees(lot.emd),
    status: lot.status ?? null, permalink: origin + lotPath(tender.id, lot.id), source: sourceFor(tender, lot).url,
    checked: checkedAt(tender.checked) ?? null, attribution: fromPin ? attribution : null,
  };
}

const marks: Record<string, string> = { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' };
const esc = (text: string) => text.replace(/[&<>"']/g, c => marks[c]);

const font = 'system-ui,-apple-system,"Segoe UI",Roboto,Helvetica,Arial,sans-serif';
const line = (text: string | null, style: string) => text === null ? [] : [`<p style="margin:0;${style}">${esc(text)}</p>`];

export function cardHtml(card: Card, siteName: string) {
  const place = [card.district, card.state].filter(Boolean).join(', ');
  const kind = [card.category, card.division].filter(Boolean).join(' · ');
  const money = [card.estimate && 'Estimate ' + card.estimate, card.emd && 'EMD ' + card.emd].filter(Boolean).join(' · ');
  const muted = 'color:#9aa0a6;font-size:13px;line-height:1.4;';
  const footer = `Source: ${card.buyer} · via ${siteName}` + (card.checked ? ` · checked ${card.checked}` : '');
  return [
    `<article style="box-sizing:border-box;max-width:420px;padding:16px;border:1px solid #2b2f36;border-radius:8px;background:#121417;color:#e8eaed;font-family:${font};font-size:15px;line-height:1.45;">`,
    ...line(card.status && card.status[0].toUpperCase() + card.status.slice(1), 'color:#9aa0a6;font-size:12px;text-transform:uppercase;letter-spacing:.04em;'),
    `<h3 style="margin:0 0 6px;font-size:17px;line-height:1.3;color:#e8eaed;">${esc(card.title)}</h3>`,
    ...line(card.buyer, muted),
    ...line(kind || null, muted),
    ...line(place || null, muted),
    ...line(card.closes && 'Closes ' + card.closes, 'margin-top:8px;'),
    ...line(money || null, ''),
    `<p style="margin:12px 0 0;"><a href="${esc(card.permalink)}" target="_blank" rel="noopener" style="color:#5eead4;">View tender</a></p>`,
    ...line(card.attribution, 'margin-top:8px;color:#9aa0a6;font-size:11px;'),
    ...line(footer, 'margin-top:8px;color:#9aa0a6;font-size:11px;'),
    '</article>',
  ].join('\n');
}
