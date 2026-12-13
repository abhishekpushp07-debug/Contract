# Reconstruct an offline audit history

Use Python 3.11+, local IANA time zones and a trusted private POSIX directory.
A query identifies an observation and a UTC instant. The observation selects
one source, tenant, tender and lot. The answer includes subsequent eligible
changes in that stream up to the query time. An anchor that was still unknown
then gives `unknown-observation`.

## Recover two archived deadlines

Run from the repository root in a fresh directory.

```sh
umask 077
mkdir -p private/trail
python3 -B - <<'PY'
import json
from pathlib import Path
from trail import archive_ids, reconstruct
for lot in ("01", "02"):
    ids = archive_ids("bsbccl-nit04-2026", lot)
    at = "2026-12-11T21:00:28Z"
    result = reconstruct(ids[0], at)
    print(lot, result["snapshot"], result["observation_order"])
    with Path(f"private/trail/lot-{lot}.json").open("x") as out:
        json.dump(dict(observation_id=ids[0], at=at), out)
assert reconstruct(ids[0], "2026-12-11T21:00:20Z")["snapshot"] is None
PY
./tenderctl trail reconstruct --input private/trail/lot-01.json --out private/trail/01
./tenderctl trail reconstruct --input private/trail/lot-02.json --out private/trail/02
```

Inspect each `trail-decision.json`. Check the [original invitation](../sources/data/originals.json),
[reviewed trace](../sources/data/traces.json) and [public catalogue](../data/sample.json)
against the [issuer citations](../sources/trace.md). The archive reader also
checks the [lot revision](../indexing/README.md) and source graph. Each
citation ID binds the scope, URL with page number and recorded observation.
The dated documents determine revision order. Times below are issuer-local
submission times. The original document check comes from the instructions
citation on page 2 of the same PDF. The cutoff itself appears on page 1.

| Issued in 2026 | Lot | Page and item | Submission in June 2026 | Observed 11 December 2026 UTC |
| --- | --- | --- | --- | --- |
| 30 April | 01 and 02 | 1, item 4 | 10 June 15:00 | 21:00:19 |
| 26 May | 02 | 1, item 1 | 15 June 15:00 | 21:00:27 |
| 13 June | 02 | 1, item 1 | 22 June 15:00 | 20:59:36 |

Darbhanga retains revision 1. Saharsa ends on revision 3. Its observations
arrived in order 3, 1, 2. At 21:00:20, the missing middle correction prevents
a continuous history. Archived observations become usable after the end of
their recorded UTC second. The archive preserves local minutes and leaves UTC
conversion unresolved. It contains no original bytes, historical software
versions, exact deployment times, first publication instant or live status.
An archive result identifies what the reviewed evidence supports. It cannot
prove what a particular visitor saw during June.

## Reconstruct recorded site changes

Pass the trusted journal context to `reconstruct(observation_id, at, panel=context)`.
The same request as JSON is `{"observation_id": "...", "at": "...", "context": {...}}`.
The CLI and `replay(request)` both use this API. Try a synthetic private history.

```sh
python3 -B - <<'PY'
from trail import append, observation_id, replay
from trail.fixtures import scope, capture, request
import json
from pathlib import Path
target = scope("Bridge8")
first = capture(target, 1, dict(deadline="2026-07-17 11:00 IST", emd="9000"))
later = capture(target, 2, dict(deadline="2026-07-21 16:30 IST"), day=12)
later["review"] = dict(actor="Operator", case="Ticket7", reason="issuer-correction", field="deadline")
rows = append([], first)
assert append(rows, first) == rows
rows = append(rows, later)
panel = request([first, later], rows=rows)
assert panel["observation_id"] == observation_id(target, first["observation"])
assert replay(panel)["snapshot"]["revision"] == 2
assert replay(dict(panel, at="2026-06-11T00:00:00Z"))["snapshot"]["revision"] == 1
with Path("private/trail/panel.json").open("x") as output:
    json.dump(panel, output, sort_keys=True)
PY
./tenderctl trail reconstruct --input private/trail/panel.json --out private/trail/review
```

* Use a trusted host to populate the context. See the [example constructors](fixtures.py)
  for its exact shape. Each event has an exact scope, increasing `revision`
  from 1, an [observation](../provenance/README.md), capture adapter, release
  parser, schema and rules, page inventory, paragraph pointers and `shown_at`.
  Use UTC seconds ending in Z for clocks. Supply a reviewed display time
  at or after processing. The query includes changes displayed at that instant.
  A later receipt cannot establish an earlier display.
* The restricted capture format is UTF-8 text, one page per form-feed
  segment and one paragraph per newline-delimited line. Number both from 1.
  Use a line such as `deadline = 2026-07-17 11:00 IST` with the exact raw
  field spelling. Use time fields for `deadline` and `published`, decimal
  text for `emd` and `rate`, and text for `status` (open, closed, awarded
  or withdrawn). Partial source times retain their precision and uncertainty.
  Supply each changed field with its own evidence. Omitted fields carry
  forward with their original revision, pointer, review and signature.
  A new assertion supersedes prior evidence even if the value is unchanged.
  Null assertions are invalid. Use the journal revision for the extraction sequence. No PDF
  parsing, OCR or cryptographic signature verification occurs.
* `append` returns a new list and checks the existing chain. An exact retry
  preserves the acquisition ID, which binds scope, URL, observed time and
  original byte digest. Append a new observed correction to change a value.
  The caller must preserve the append-only store and independently attest
  its expected head. A party able to replace both records and trust anchors
  can replace the history. Optional `attempts` recheck retries and attempted
  rewrites against the corresponding recorded prefixes without effect.
* A trusted operator supplies current [access](../access/README.md) assignments
  separately from `at`. The internal path checks the access-reviewer role
  via policy inventory and requires a distinct, externally approved
  `audit.export` grant for that actor, exact scope and head. Start is inclusive,
  expiry and revocation exclusive, maximum one day. Inventory access alone
  grants no export. Public preview checks `notice.read`, current metadata
  terms for the exact notice URL and a trusted head. It returns only the
  tender and lot IDs, revision, deadline and status. No action confers
  publisher permissions, mirrors attachments, deletes data or changes a
  deployment. Supply only permitted captures with verified rights and
  synthetic placeholders for restricted fields. Keep credentials, signed
  URLs and personal information out of every input.
* Optional `monitor` data covers expected critical changes, unresolved
  defects, two dated storage counters in bytes and an independent reading
  of the effective deadline. The check uses the latest displayed deadline
  assertion, including its field-specific reviewer, signature, value,
  revision, page, paragraph and source digest. An unsigned replacement
  invalidates an older signed reading. Until a deadline has been recorded,
  the monitor returns a null published value and null effective revision. Verify the person,
  signature and measurement evidence independently. Missing critical
  changes withhold the snapshot. Inspect any unresolved defects, failed
  readings, opaque case references and source rules before relying on output.
* For a separate single-stream [revision ledger](../schemas/README.md), use
  `reconcile_ledger(panel, database)` from Python. Verify access to the entire
  private database first. The new reader checks the schema, inventory and
  stored projection against its independent rebuild. Each selected revision
  must have the same scope, number, recorded known/display time, deadline
  and receipt URL, observation time and digest. Use this only where the two
  clocks coincide by evidence and the ledger retains deadline evidence at
  each revision. An unrelated journal update reuses the last deadline receipt.
  The caller verifies the database path and custody. Delivery details stay
  outside the report.

## Replay and limits

Use a unique-key UTF-8 JSON file. Input and sorted representation each fit
in 1 MiB. Use at most 20 nested levels, 128 keys per object, 262,144 characters
per string, 256 total rows and 128 selected revisions. All results are
private. A successful command means the owner-only file was created.
Check its status for denials, integrity failures, missing data and warnings.
Use a fresh destination for every invocation. No command contacts the issuer.

```sh
python3 -B -m unittest discover -s trail/tests -v
./tenderctl trail reconstruct --case P089.19 --out private/trail/as-of
./tenderctl trail reconstruct --case C089.05 --out private/trail/versions
./tenderctl trail reconstruct --case all --out private/trail/all
```

Each of P089.01–26 includes synthetic inputs, independently checked facts,
a specific rejected defect and replays from sorted and reversed JSON keys.
C089.05 includes both capture adapter and parser revision examples.
