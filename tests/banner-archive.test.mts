import test from 'node:test';
import assert from 'node:assert/strict';
import { liveStatus } from '../lib/banner.ts';
import { current, search } from '../lib/search.ts';
import * as tenders from '../app/api/v1/tenders/route.ts';

test('archive mode answers mode archive and never claims live data', async () => {
  assert.equal(search({}).mode, 'archive');
  assert.equal((await tenders.GET(new Request('http://localhost/api/v1/tenders')).json()).mode, 'archive');
  assert.equal(liveStatus(current().edition), undefined);
  // An archive-labelled edition is never live, even with a time.
  assert.equal(liveStatus({ digest: 'x', source: 'archive', refreshFailed: false, generatedAt: '2026-12-15T08:02:30Z' }), undefined);
});
