// Rupee amounts in Indian units: parsing what a visitor types, naming what a filter holds, and the value presets.
const LAKH = 100000n, CRORE = 10000000n;
const money = new Intl.NumberFormat('en-IN', { maximumFractionDigits: 2 });

// "50 lakh", "50 L", "1.5 crore", "2 Cr", "₹1,25,000", "125000" -> whole rupees as text. Anything else is undefined.
// Fractions are accepted only when they come to whole rupees, and a misplaced comma never makes a different number.
export function parseAmount(text: string): string | undefined {
  const m = /^₹?\s*(\d[\d,]*(?:\.\d+)?)\s*(lakhs?|lacs?|l|crores?|cr)?$/i.exec(text.trim());
  if (!m) return undefined;
  const [whole, fraction = ''] = m[1].split('.');
  if (whole.includes(',') && !/^\d{1,2}(?:,\d{2})*,\d{3}$/.test(whole)) return undefined;
  const digits = whole.replaceAll(',', '');
  if (!m[2]) return fraction.length <= 2 ? digits + (fraction ? '.' + fraction : '') : undefined;
  const unit = /^c/i.test(m[2]) ? CRORE : LAKH;
  const scale = unit === CRORE ? 7 : 5;
  if (fraction.length > scale) return undefined;
  return String(BigInt(digits) * unit + BigInt((fraction + '0'.repeat(scale)).slice(0, scale)));
}

// ₹10 lakh, ₹1.5 crore, ₹1.25 lakh; otherwise ₹ with Indian digit grouping.
export function formatAmount(value: number | string): string {
  const n = Number(value);
  if (!Number.isFinite(n)) return '₹' + value;
  const unit = (size: number, name: string) => {
    const x = n / size;
    return Math.abs(x * 100 - Math.round(x * 100)) < 1e-6 ? '₹' + money.format(Math.round(x * 100) / 100) + ' ' + name : undefined;
  };
  return (n >= Number(CRORE) && unit(Number(CRORE), 'crore')) || (n >= Number(LAKH) && n < Number(CRORE) && unit(Number(LAKH), 'lakh')) ||
    '₹' + money.format(n);
}

export type ValuePreset = { id: string; label: string; min?: string; max?: string };
export const valuePresets: ValuePreset[] = [
  { id: 'to-10l', label: 'Up to ₹10 lakh', max: '1000000' },
  { id: '10l-50l', label: '₹10 lakh – ₹50 lakh', min: '1000000', max: '5000000' },
  { id: '50l-1cr', label: '₹50 lakh – ₹1 crore', min: '5000000', max: '10000000' },
  { id: '1-5cr', label: '₹1 – 5 crore', min: '10000000', max: '50000000' },
  { id: '5-25cr', label: '₹5 – 25 crore', min: '50000000', max: '250000000' },
  { id: '25-100cr', label: '₹25 – 100 crore', min: '250000000', max: '1000000000' },
  { id: 'over-100cr', label: 'Above ₹100 crore', min: '1000000000' },
];

const same = (a: string | undefined, b: string | undefined) => (a ? Number(a) : undefined) === (b ? Number(b) : undefined);

// The preset a min/max pair is exactly equal to: '' for no range, 'custom' for any other pair.
export function presetFor(min: string, max: string): string {
  if (!min && !max) return '';
  return valuePresets.find(p => same(p.min, min) && same(p.max, max))?.id ?? 'custom';
}
export function presetBounds(id: string): { estimateMin: string; estimateMax: string } {
  const p = valuePresets.find(x => x.id === id);
  return { estimateMin: p?.min ?? '', estimateMax: p?.max ?? '' };
}
export function customLabel(min: string, max: string): string {
  const lo = min && formatAmount(min), hi = max && formatAmount(max);
  return 'Custom: ' + (lo && hi ? lo + ' – ' + hi : lo ? lo + ' and above' : 'up to ' + hi);
}
