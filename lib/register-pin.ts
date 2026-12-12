import { createHash } from 'node:crypto';
import publication from '../register/data/public.json' with { type: 'json' };

// Computed only after independent review. Never derive the expected digest at build time.
const reviewedDigest = '7e7a857f0a7178870cf4c563f2d6e2a6e45c8c604611c5cd2d06623baa7583f1';

export function publicationDigest(snapshot: unknown = publication) {
  const canonical = JSON.stringify(snapshot, (_, value) => {
    if (!value || typeof value !== 'object' || Array.isArray(value)) return value;
    return Object.fromEntries(Object.keys(value).sort().map(key => [key, value[key]]));
  });
  return createHash('sha256').update(canonical, 'utf8').digest('hex');
}

export function requireReviewedPublication(snapshot: unknown) {
  if (publicationDigest(snapshot) !== reviewedDigest) throw new Error('Unreviewed register publication');
}
