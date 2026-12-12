// Public read model. Dates are local issuer timestamps, never browser time.
export type Evidence = { label: string; url: string; note?: string };
export type WorksiteDistrict = { state: string; district: string };
export type Lot = {
  id: string; title: string; district?: string; city?: string; state?: string;
  // Several evidenced worksites in one state, without attributing a single district.
  workDistricts?: string[];
  status?: 'withdrawn' | 'cancelled'; deadline?: string; estimate?: number; emd?: number;
  changes: { from: string; to: string; evidence: Evidence }[];
  evidence: Evidence[]; notes: string[]; aliases?: string[];
};
export type Tender = {
  id: string; reference: string; title: string; buyer: string; category: string;
  source: string; issued?: string; checked?: string; matchedLotId?: string; lots: Lot[]; aliases?: string[];
};
export type Query = {
  q?: string; state?: string; district?: string; category?: string; amended?: boolean;
  ids?: string[]; sort?: 'relevance' | 'deadline' | 'value'; cursor?: string;
};
export type Results = {
  items: Tender[]; total: number; states: string[]; districts: WorksiteDistrict[]; categories: string[];
  asOf: string; mode: 'archive'; next: string | null;
};
