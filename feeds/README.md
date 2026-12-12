# Import an approved supplier export

Use Python 3.11+ on Linux to reconstruct one supplier stream from already
authorized files. Each run starts with an empty ledger and requires its full
ordered input history. It produces a private operator report. It cannot
download files, verify a signature, update the website, redistribute material
or send an alert.

## Try a correction

This synthetic supplier submits two lots, repeats the delivery and extends
one deadline. Run from the repository root in a private checkout.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from copy import deepcopy
from feeds.examples import agreement, delivery, notice
import json

panel = agreement()
first = notice(42, lot="A", emd=None)
second = notice(42, lot="B")
batch = delivery(panel, [first, second], fmt="csv")
panel["deliveries"].append(deepcopy(batch))
changed = dict(first, deadline="2026-07-09T17:00:00Z", visible_at="2026-06-02T06:00:00Z")
delivery(panel, [changed, second], sequence=13, day=2, fmt="csv")
with open("private/feed.json", "x", encoding="utf-8") as out:
    json.dump(panel, out, ensure_ascii=False, indent=2)
PY
./tenderctl feeds import --input private/feed.json --out private/feed-run
```

Inspect `private/feed-run/supplier-delivery.json` after a zero exit. Expect
`applied`, `duplicate`, `applied`. The final `changes` list has one correction
for supplier S042, official W/042/2026-27 and lot A. Lot B retains its single
version. The example derives a matching checksum for invented bytes. In
operation obtain the expected digest, count and sequence independently.

The Python entry point is `feeds.import_batches(panel)`. Use
`feeds.read_history(report, source_key, supplier_id, lot)` for an exact
supplier and lot read with a predecessor check, or
`feeds.read_delivery(report, sequence)` for all receipts of that sequence.

## Supply a private panel

Review [the sample builder](examples.py) for complete field names. Use a
regular UTF-8 JSON file of at most 2 MiB with unique members. Choose a fresh,
trusted directory on a local filesystem supporting hard links. The CLI uses
private files, refuses symlink destinations and never replaces a result.
Keep secrets, signed links, personal information and unapproved material out
of every field. Treat all text and links as untrusted.

* `agreement` identifies the supplier as buyer, source ID, tenant, selector,
  static HTTPS URL and [onboarding key](../sources/onboarding.md). The
  `identity` must include the exact cited supplier profile. Identify one
  contract, product, coverage, issuer (`official_source`, `issuer_tenant`,
  `issuer_origin`), nightly or weekly cadence, approved schemas and clock.
  `source_visibility` measures from each revision's first source visibility.
  `batch_observation` measures from supplier preparation. Both end at receipt.
* Supply the [dated policy snapshots](../rights/README.md) for the feed
  URL, supplier owner and product as document class. The importer checks
  `extract` at `as_of` and continuous `retain` from each receipt through
  `as_of`, under the named contract. Missing, conflicting or expired
  permissions block the entire reconstruction before decoding. The separate
  `derivative` check is informational. Redistribution always stays disabled.
  Authenticate the terms, custody, identity, independent sample and clocks
  externally. Enforce the earliest `retain_until` and any earlier withdrawal
  on all private inputs and outputs outside this module.
* Set the trusted `first_sequence` and 1–16 `deliveries` in receipt order.
  Repeat the source key, contract and product on each envelope. Include
  sequence, schema, filename, format, encoding, supplier observation
  (`observed_at`), receipt time (`received_at`), expected lowercase SHA-256
  of the delivered bytes, padded standard `body_b64`, and trailer `count`
  excluding the header. All clocks, including processing time `as_of`,
  are UTC timestamps to seconds ending in Z.
* Supported formats are `csv` with a header and `json` with `columns` and
  `rows` arrays. Use `utf-8` or `utf-8-sig`. Gzip detection uses magic
  bytes, regardless of filename. One member, 512 KiB each for received and
  expanded bytes, and 512 rows per batch are the limits. No archive paths
  are opened. The [adapter](../adapter/README.md) validates the profile,
  binds row evidence and normalizes the first five columns. It enforces
  a cooperative one-second parsing budget per delivery.

Version v1 requires this exact column order.

```text
official_id,title,lot,amount,emd,supplier_id,official_source,issuer_tenant,original_url,visible_at,deadline,attachments,action
```

Version v2 adds `zone` at the end. Undeclared versions pause import for
review. A mismatched approved header quarantines the batch. Supply literal,
nonempty identifiers including any suffix, a lot and title, and the contracted
issuer and tenant. The optional original URL must use the exact issuer origin.
Use decimal strings in rupees with up to two fractional digits or integer
rupees. Output uses integer paise. Attachments are unique role strings in a
JSON array, also for CSV cells. An empty array confirms no files. Null means
unknown. Money, original URL, deadline and attachments may use JSON null or
a blank CSV cell. The issuer visibility timestamp is required.

## Read the result

* Inspect top-level `status` even on command success. `blocked` releases no
  rows. `review` can contain accepted batches alongside rejected receipts.
  Correct the source material and replay the full history before using it.
  Only `complete` permits an independent comparison. `panel_sha256` binds the
  report to the sorted compact UTF-8 panel JSON. Retain the permitted original
  separately to inspect cited rules and source rows.
* A sequence gap reports the missing inclusive range and leaves
  `next_sequence` unchanged. An exact repeat at the same sequence, allowing
  a new receipt time or filename, is a duplicate. A later unchanged snapshot
  advances the sequence without new versions. Corrections preserve the
  previous reference, source digest, row, delivery clocks and both IDs.
  Supplier and issuer aliases must stay one-to-one within a lot. Each batch
  applies atomically. A bad row rejects the whole batch.
* Use full rows for `upsert`, `withdraw` and `restore`. Withdrawal and
  restoration require matching prior state on the exact lot. Omission never
  withdraws anything. Past deadlines on unwithdrawn records warn of possible
  supplier staleness. Confirm current status with the issuer.
* The optional `sample` uses the same stream, issuer and coverage plus
  evidence, observation time, and a half-open UTC window from `start` to
  `end`. Supply independent official ID, lot and attachment inventories.
  See `sample()` in the example builder. For each lot, find the last version
  observed by the supplier and received by the operator by the sample's
  `observed_at` (inclusive). Exclude that lot if no version was available,
  it was withdrawn then, or its visibility fell outside the window. Later
  receipts cannot change the historical sample. Intersection
  and union count distinct notice IDs. Missing files count distinct expected
  roles per lot. Unknown inventories can leave that total null. Multiple
  files sharing a role require separate assessment. These figures describe
  the caller's sample only.

## Verify the examples

```sh
python3 -B -m unittest discover -s feeds/tests -v
./tenderctl feeds import --case P027.17 --out private/correction
./tenderctl feeds import --case C027.05 --out private/aliases
./tenderctl feeds import --case all --out private/feed-checks
```

Each P027.01–26 produces its own `P027.nn/supplier-delivery.json`.
C027.05 includes P027.05 and P027.06. Each check replays the supplied
fixture and requires detection of a specific altered decision.
