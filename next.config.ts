import type { NextConfig } from "next";

import { createHash } from 'node:crypto';
import { readFileSync } from 'node:fs';

const local = process.env.CONTRACT_ARCHIVE === 'local';
// Live mode reads verified editions at runtime. Its bundled sample fallback stays pinned.
const live = process.env.CONTRACT_ARCHIVE === 'live';
const input = readFileSync(local ? 'data/archive.local.json' : 'data/sample.json');
const config: NextConfig = {
  // Pin server-rendered results and API routes to the same snapshot at build time.
  env: {
    CONTRACT_ARCHIVE: local ? 'local' : live ? 'live' : 'sample',
    CONTRACT_SNAPSHOT: createHash('sha256').update(input).digest('hex'),
  },
  poweredByHeader: false,
  devIndicators: false,
  // Long-lived caches are reserved for fingerprinted immutable assets.
  async headers() {
    return [{
      source: '/:path*',
      headers: [
        { key: "X-Content-Type-Options", value: "nosniff" },
        { key: "Referrer-Policy", value: "no-referrer" },
        { key: "X-Frame-Options", value: "DENY" },
        { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=()" },
        // L11.07: headers are fixed at build, so CONTRACT_INDEXABLE=1 must be set for the build as well as the server.
        ...(process.env.CONTRACT_INDEXABLE === "1" ? [] : [{ key: "X-Robots-Tag", value: "noindex, nofollow" }]),
      ]
    }];
  }
};

export default config;
