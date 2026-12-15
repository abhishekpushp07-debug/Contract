// Query string for /api/v1/buyers. The selected worksite state narrows the list.
export function buyerQuery(values: { q: string; cursor: string; scope: string; state?: string }) {
  return new URLSearchParams(Object.entries(values).filter(([, value]) => !!value) as [string, string][]).toString();
}
