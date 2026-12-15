import type { Filters } from './filters.ts';
// Public read model. Dates are local issuer timestamps, never browser time.
export type Evidence = { label: string; url: string; note?: string; access?: 'source-only' | 'mirrored' };
export type WorksiteDistrict = { state: string; district: string };
export type Lot = {
  id: string; title: string; district?: string; city?: string; state?: string;
  // Several evidenced worksites in one state, without attributing a single district.
  workDistricts?: string[];
  status?: 'withdrawn' | 'cancelled'; deadline?: string; estimate?: number; emd?: number;
  emdPercent?: number; timeZone?: 'IST'; submissionStart?: string; submissionStartEvidence?: Evidence;
  changes: { from: string; to: string; evidence: Evidence }[];
  evidence: Evidence[]; notes: string[]; aliases?: string[];
  // files the issuer's portal lists for this lot; no link, download them on the portal
  portalFiles?: { name: string; kind: string; size?: number }[];
};
export type SourceTrace = {
  reference: string; issuedOn: string; noticeUrl: string; noticeObservedAt: string;
  instructions: string; instructionsUrl: string; instructionsObservedAt: string;
  destination: string | null; amendmentUrl: string; amendmentObservedAt: string; qualification: string;
  changes: {lot: string; issuedOn: string; from: string; to: string; url: string; observedAt: string}[];
};
export type Tender = {
  hasSourceTrace?: boolean; refreshFailed?: boolean; division?: string;
  // Optional reviewed age limit for this exact successful observation.
  checkPolicy?: { buyer: string; source: string; checked: string; asOf: string; maxAgeMinutes: number };
  id: string; reference: string; title: string; buyer: string; category: string;
  source: string; issued?: string; checked?: string; matchedLotId?: string; lots: Lot[]; aliases?: string[];
};
export type Query = Filters & {
  scope?: 'national';
  q?: string; state?: string; city?: string; district?: string; category?: string; buyer?: string; amended?: boolean;
  ids?: string[]; sort?: 'relevance' | 'deadline' | 'value'; cursor?: string;
};
// A catalogue label can identify a publishing office. It carries no legal ID.
export const buyerNameLimit = 256;
export type BuyerQuery = Pick<Query, 'q' | 'cursor' | 'scope'>;
export type BuyerResults = {
  items: { name: string; count: number }[]; total: number; asOf: string; next: string | null;
};
export type Results = {
  hasSubmissionStarts: boolean;
  departmentPortal?: { name: string; url: string };
  items: Tender[]; total: number; states: string[]; districts: WorksiteDistrict[]; categories: string[];
  asOf: string; mode: 'archive' | 'live'; stale?: true; next: string | null;
};
