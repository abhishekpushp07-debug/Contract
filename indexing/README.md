# Propagate reviewed corrections to offline search

Use Python 3.11+, SQLite and a private POSIX directory. Each lot has a
versioned search document. A delayed older revision cannot replace a newer
one, even if its observation time is later. A queued correction withholds
the previous copy until the new edition is ready. Check the returned
warnings, pending count and evidence before using the results.

## Rebuild the public archive for the Saharsa example

From the repository root, use a fresh directory. These commands read the
checked-in public sample, original notices and reviewed change traces.
Version 3 moves lot 02 to 22 June. Version 2 arrives second.

```sh
umask 077
mkdir -p private/index-example
python3 -B - <<'PY'
import json
from pathlib import Path
from indexing import archive_revision

changes = [archive_revision("bsbccl-nit04-2026", "02", v) for v in (3, 2)]
with Path("private/index-example/batch.json").open("x") as out:
    json.dump(dict(revisions=changes), out)
PY
./tenderctl indexing index-projection --input private/index-example/batch.json \
  --database private/index-example/index.sqlite --out private/index-example/run
python3 -B - <<'PY'
import json
from pathlib import Path
from indexing import archive, index_projection

root = Path("private/index-example")
receipt = json.loads((root / "run/indexing-decision.json").read_text())
assert [w["status"] for w in receipt["writes"]] == ["indexed", "stale"]
snapshot = index_projection(dict(revisions=[]), database=root / "index.sqlite")
assert snapshot["documents"][0]["deadline"] == "2026-06-22T15:00"
with (root / "archive.local.json").open("x", encoding="utf-8") as out:
    json.dump(archive(snapshot), out, ensure_ascii=False)
PY
node --experimental-strip-types --input-type=module <<'JS'
import { readFileSync } from 'node:fs'
import assert from 'node:assert/strict'
import { makeCatalogue, parseQuery } from './lib/search.ts'

const rows = JSON.parse(readFileSync('private/index-example/archive.local.json','utf8'))
const asOf = rows.map(t => new Date(t.checked).toISOString().slice(0,10)).sort().at(-1)
const { search } = makeCatalogue(rows, asOf)
for (const params of ['q=Saharsa','state=Bihar&district=Saharsa&amended=1']) {
  const result = search(parseQuery(new URLSearchParams(params)))
  const tender = result.items.find(t => t.id === 'bsbccl-nit04-2026')
  assert.equal(tender.matchedLotId,'02')
  assert.equal(tender.lots[1].deadline,'2026-06-22T15:00')
  assert.equal(tender.lots[0].deadline,'2026-06-10T15:00')
  assert.equal(tender.hasSourceTrace,true)
}
JS
```

The website and API share `lib/search.ts`. The generated file is a complete
`Tender[]` for that catalogue. For a separate local Next build, place a fresh
copy at `data/archive.local.json` in the build directory and use the existing
`CONTRACT_ARCHIVE=local` setting at build and runtime. A changed archive
requires a new build. This example does not modify the website or publish
anything.

Only the bundled public traces can be reconstructed this way. Version 1 is
the original submission deadline. Subsequent versions follow the ordered
lot-specific citations in `sources/data/traces.json`. The archive namespace
is local to this sample. The reader checks the original, source, lot and
correction chain against `data/sample.json`. The exporter accepts only
latest matching documents, rejects pending or private revisions and
reconstructs the selected deadlines and changes from the public chain.
Editorial notes and untouched records come from the sample. The sample
already includes these reviewed corrections. The rebuilt archive should
contain the same public facts. Neither the SQLite store nor the private
report is a website input.

## Index another reviewed lot

`index_projection(revision, database=None)` accepts one object or an ordered
batch with a `revisions` list. The CLI accepts the same JSON. Omitting
`database` starts a fresh in-memory store. For example, a reviewed synthetic
record can carry an exact reference, day-only close and a permitted passage.

```python
from indexing import index_projection
from indexing.examples import row, find

source = row(8, lot="03", title="भवन निर्माण", reference="ABC/04-C",
             deadline="2026-06-30", documents=[
                 dict(role="SBD", document="spec-8", access="index_text",
                      pages=[dict(page=5, text="Copper drain pipes")])])
result = index_projection(dict(revisions=[source], queries=[
    find(source, reference="ABC/04-C"), find(source, q="drain pipes")]))
assert result["documents"][0]["deadline_utc"] is None
assert result["results"][1][0]["pointers"] == [dict(document="spec-8", page=5)]
```

The [example constructor](examples.py) illustrates the envelope. Replace the
synthetic fields with independently reviewed source data.

* Supply `buyer`, `source_id`, `tenant`, `selector`, `source_key`, canonical
  `tender_id`, exact printed `lot`, positive integer `revision`, UTC
  `observed_at` to seconds ending in Z, `title` and `evidence`. Use the
  [identity ledger](../identity/README.md) IDs. The source hash must agree
  with buyer, source and tenant. The evidence contains the same `revision`,
  a `citation` and a `scope` with source key, tenant, selector, tender ID and
  lot. The scope determines the document key and stable shard. The caller
  establishes the authoritative sequence, transcription, identity, access
  rights and citation accuracy. The reader checks supplied consistency and
  cannot authenticate an issuer.
* Optional `reference` preserves case and punctuation. `estimate_inr` uses
  integer rupees. Missing amounts stay null. Use modern Indian civil time
  for `deadline` as YYYY-MM-DD or YYYY-MM-DDTHH:MM. Date precision leaves
  the time unknown. `publication` needs `local` to the minute and
  `basis="Asia/Kolkata"`. Keep `warnings` as strings and extra source
  fields in the string map `extra`.
* Use a reviewed [timeline](../timeline/README.md) lot status for
  `lifecycle`. Supported values are open, closed, estimated_closed, awarded,
  cancelled, withdrawn and unknown. Missing status stays unknown. Use
  unknown for unresolved conflicts. An open reading requires a current
  window at observation. Cancelled and withdrawn lots require a null or
  absent deadline and move to `tombstones`. No clock advances status
  automatically. Submit a new reviewed revision when the view changes.
* Optional `locations` rows have `lot`, `role` (worksite or delivery), typed
  district `key` and `citation`. Use verified district keys from
  [geocoder](../geocoder/README.md) locations. Optional `categories` rows
  contain `lot`, `category` and `citation`. Use reviewed
  [T3 assignments](../taxonomy/README.md) that apply to this lot.
  Queries include matching ancestors. Preserve supporting evidence outside
  the index. See [integration tests](tests/test_integration.py) for examples.
* Each optional `evidence.documents` item needs a version-specific
  `document`, `role` and `access`. Only `index_text` permits reviewed
  `pages` containing positive `page` and raw single-line `text`. Other modes
  are `link_only`, `downloadable`, `restricted` and `unknown`. Availability
  flags describe the supplied observation and confer no access. Exclude
  restricted text, personal data, credentials and signed URLs.
* Each query requires source key, tenant and selector. Optional filters
  are `lot`, exact `reference`, `district`, `category`, `lifecycle` and `q`.
  All folded query terms must match one title or one permitted passage.
  Unicode normalization preserves vowel marks. A hit returns the indexed
  key, tender ID, lot, revision and matching page pointers. Private reports
  contain the entire store snapshot. Protect them for all represented tenants.

## Retry, rebuild and audit

The canonical write and its outbox event commit together per revision.
A later error in a batch can leave earlier commits intact. Each key retains
one current outbox slot, including acknowledged attempts. Equal-version
retries must match the semantic fingerprint, which excludes the revision
and observation clock. An older update is stale. A newer commit supersedes
any unfinished older event. Applying a copy and acknowledging it are atomic.
The report distinguishes physical counts from withheld and pending rows.

* For a durable retry, call `index_projection({"revisions": [], "drain": True},
  database=path)`. Test interruptions with optional `faults` entries naming
  a one-based `position` and `fail` of `before_outbox`, `temporary` or `defer`.
  These exercise rollback, a failed copy transaction or delayed delivery.
  A supplied `as_of` UTC audit clock measures the oldest pending observation
  age in seconds per source and selector.
* `repair` rebuilds just one shard (0–3) from local canonical rows. Routing
  uses the SHA-256 of the sorted scope JSON modulo four. `replacement` with
  a new `alias` and complete `revisions` stages a separate generation and
  compares every key and payload before a transactional switch. Incomplete
  generations are discarded. Maintenance follows optional delivery retries.
* Audit `highlights` by exact `scope`, `revision`, `document`, `page` and
  literal `text`. Missing canonical identity is an orphan. An optional
  `key_sample` compares independent lists of unique database and index keys.
  `storage_sample` takes `before_bytes`, `after_bytes` and `added_records`.
  Growth uses decimal GB and reflects the supplied measurements only.

Use trusted owner-controlled directories with SQLite locking and hard
links. Protect the store from direct modification. One connection serves
one call. CLI input requires regular UTF-8 JSON, unique fields, no floats,
and a maximum of 1 MiB both on disk and in sorted form. Maximums include
256 revisions per write batch, 16 queries, 128 highlights, 32 files per lot,
64 pages per file and 2,048 canonical rows totaling 8 MiB. A replacement
must also fit the input limit. Reports are written privately without
replacement after database operations. Retry with a new output directory
if publication of the private decision fails.

## Verification

```sh
python3 -B -m unittest discover -s indexing/tests -v
./tenderctl indexing index-projection --case C074.15 --out private/index-pair
./tenderctl indexing index-projection --case all --out private/index-all
```

Each P074.01–26 writes its own `indexing-decision.json` with independent
expected facts, a targeted defect and a second execution after JSON
serialization. C074.15 covers P074.15 and P074.16. Later C selectors advance
one case. To replay a saved decision use
`index_projection(receipt["fixture"]) == receipt["decision"]`.
