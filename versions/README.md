# Find the supported revision of a tender document

Use Python 3.11+ on a trusted POSIX filesystem with hard links and SQLite.
This private, offline reader checks saved copies, citations and access rules.
The caller independently verifies the source, its authority, the grants,
the applicability of orders and the completeness of the supplied history.
A checksum can detect an edited record. It cannot authenticate the issuer.

## Try an official replacement followed by a stale mirror

Run from the repository root in a new private directory. The synthetic
helpers create complete example captures and reviews on a reserved domain.
Here the public file location stays the same across two issuer revisions.
A replica later supplies the older bytes.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from versions import choose, historical_read, record_id
from versions.fixtures import book, observation

old = observation("pier", 2, book(24), lot="2", label="R4")
new = observation("board", 18, book(29), lot="2", label="R8", previous="R4")
slow = observation("cache", 54, book(24), lot="2", label="R4", mirror=True,
                   path="slow/BOQ.xlsx")
record = record_id(new["source"])
request = dict(ref="board", record_id=record, digest=new["source"]["digest"])
audit = dict(request, predecessor="R4")
panel = dict(as_of="2026-04-07T16:20:00Z", observations=[old, new, slow],
             reads=[request], audit=[audit], watchers=[dict(id="estimators", record_id=record)])
report = choose(panel)
history, = report["records"]
assert len(history["versions"]) == 2
assert history["current"]["label"] == "R8"
assert historical_read(panel, report, audit)["digest"] == old["source"]["digest"]
with Path("private/timeline.json").open("x", encoding="utf-8") as file:
    json.dump(panel, file)
PY
./tenderctl versions choose --input private/timeline.json --out private/result
```

Inspect `private/result/document-timeline.json`. The audit cites the earlier
issuer capture. The single watcher intent is unsent. To review one record
in Python use `lookup(panel, record)`. To check a proposed saved report
use `validate(panel, report)`. Both operations rebuild from the evidence.

## Prepare observations

* Use UTC with seconds and a trailing Z for the evaluation time `as_of`.
  Supply one to eight distinct reference IDs in `observations`. An exact
  repeated row has one effect. A changed row needs a new ID. Keep the list
  within 32 rows including retries. Use a regular UTF-8 JSON file with
  unique object keys, up to 4 MiB on disk and in sorted-key JSON with
  standard spacing. Keep signed URLs, credentials and personal data out.
* Each row contains `source`, `review` and `review_sha256`. Supply a full
  [C045 original](../objects/README.md) as `source`, including its scoped
  policy and a [C044 transfer](../transfers/README.md) with one completed
  step. Submit each revision separately. Each body must fit in 512 KiB.
  The transfer must verify against the actual bytes, static attachment
  anchor and reviewed [C041 manifest](../manifest/README.md). The stored
  filename extension must match the reported MIME type. The printed anchor
  name is retained separately. For example a legacy label `BOQ.xls` can
  identify a verified XLSX transfer. This reader does not parse binary XLS.
* Give the review a plain `citation`, UTC `processed_at` between capture and
  evaluation, and `authority` of `official` or `mirror`. Confirm that
  designation independently for every location. An official review may
  include an `assertion`, for example
  `{"label":"v2","sequence":2,"predecessor":"v1"}`. The exact anchor text
  must be R or v followed by 1–6 decimal digits without leading zeros.
  Its number must match the declared sequence. Use null for the first
  reviewed predecessor. A later assertion needs its preceding label in
  the same logical record. Review the actual predecessor relationship
  independently. After verifying the complete row set
  `row["review_sha256"] = review_digest(row)` from `versions`.
* If the issuer attachment page names an amendment, give its exact printed
  ID in `assertion.amendment` and supply the corresponding full
  [C035 panel](../amendment/README.md) in top-level `orders`.
  Use only applied BOQ orders. Set `known_at` to this replay's UTC
  `as_of` and the order panel's local cutoff to the same instant at
  UTC+05:30. The old and new identifiers, URLs, tender, lot and source
  must match the issuer chain. At least one official observation must
  match each named URL. Further official observations of either label
  can corroborate the same bytes and complete assertion. The named
  locations supply the audit citations. A conflicting digest or assertion
  on an amended edge rejects the input. The order must be known by the
  time of review. An order alone conveys no copy rights. See `order` in
  [fixtures.py](fixtures.py) for a worked example.

## Interpret the timeline

`record_id(source)` identifies the source profile, tender, lot, role,
manifest document and native attachment together. Separate entries or
lots retain separate records even if the displayed filename, URL or content
is identical. This requires a stable logical manifest entry and issuer
file key across replacements. A move to a different entry or tenant needs
independent reconciliation.

Each record keeps the following views.

| View | How to read it |
| --- | --- |
| `observations` and `chronology` | Capture order, with ties broken by reference ID. Follow each reference to its exact anchor coordinate, tenant, page digest, transfer and review. |
| `versions` | One entry per distinct SHA-256 in this record. Renames, mirrors and rollbacks can add references without creating new content. |
| `revisions` | Approved assertions in issuer sequence. A restoration of earlier bytes appears as a new assertion with `rollback` set. |
| `status` and `current` | Only a supported issuer chain can select a file. Mirrors have no vote. Branches, competing labels and differing unannounced official bytes leave a conflict. A single copy without an issuer assertion stays unknown. Inspect `warnings` before use. |
| `changes` | Comparisons between explicitly bound publisher revisions. Each names both supporting transfers. Null materiality means the supported checks did not establish a material change. |

The [document readers](../documents/README.md) support small flat PDFs
and minimal visible XLSX workbooks. The cover line `Issued: YYYY-MM-DD`
is independent of capture time. Worksheet names remain literal. The BOQ
quantity check requires a recognized pricing sheet with Item, Quantity
and Rate columns in that order, unique item descriptions and positive
numeric quantities and rates. It compares the same sheet and item across
revisions, retaining cell coordinates. A quantity difference establishes
a material change for this check. Assess all other changes separately.

ZIP comparisons use flat, unique ASCII filenames with stored or deflated
members, up to 32 entries, 512 KiB each and 1 MiB expanded in total.
No encryption, data descriptors, disk extraction or nested expansion is
supported. An unchanged member map across different ZIP digests indicates
repackaging. Unsupported content receives a warning. Verify file safety
separately before any use.

## Access and audit

* The C044 metadata grant must still be valid. Give each source scoped
  [C005 permissions](../rights/README.md) for metadata and retention at
  capture and evaluation. Missing required rights reject the whole input.
  Link and extraction permissions are separate. A withheld URL retains
  its digest. Without extraction rights the content check stays unavailable.
* Optional `reads` accepts up to 16 requests containing the exact
  `record_id`, `ref` and `digest`. A request names one specific revision
  copy. It never falls back to a same-name or same-digest sibling. Inspect
  `downloads` for C045 decisions under the public mirror rules, including
  expiry. Only `choose(panel, deliver=callback)` can pass approved bodies
  to a trusted offline Python callback as `(ref, bytes)`, after the entire
  panel validates. The CLI writes no bodies for caller inputs.
* Optional `audit` accepts up to 16 requests of that same form with an
  additional `predecessor` label. Supply the reference for the succeeding
  assertion. The result gives the predecessor's digest and citation.
  Optional `watchers` accepts up to 64 opaque `id` and `record_id` pairs.
  For an approved current change each watcher receives a deterministic
  intent in the report. Reuse its ID to deduplicate across repeated runs.
* No traffic, publication, messaging, durable storage, deletion service
  or file serving is provided. Retain private inputs, reports and copies
  only as independently permitted. Use fresh, protected output directories.
  Inspect warnings and denials even on CLI success. Invalid panels raise
  `ValueError` in Python.

## Run the checks

```sh
python3 -B -m unittest discover -s versions/tests -v
./tenderctl versions choose --case C047.03 --out private/pair
./tenderctl versions choose --case P047.24 --out private/mirror
./tenderctl versions choose --case all --out private/examples
```

The default root is `evidence/versions-choose`. P047.01 through P047.26
each write one `P047.nn/document-timeline.json` with synthetic input,
expected facts, the checked decision, a targeted negative control and a
serialized replay. C047.03 runs P047.03 and P047.04. Later C selectors
advance by one. Output files are created exclusively.
