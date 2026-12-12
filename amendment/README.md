# Track corrections to individual bid units

Use Python 3.11+ on a POSIX filesystem. The offline reader accepts founding
[lot panels](../lots/README.md), reviewed register rows and transcriptions of
issuer orders. It rebuilds the lot tree, traces changed fields to their
supporting clauses and projects [submission windows](../lifecycle/README.md).
All output stays private. The tool makes no network calls or access decisions.

## Try a correction

Run from the repository root in a fresh private directory. This fictional
example updates one deposit and leaves the two submission dates intact.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from hashlib import sha256
from pathlib import Path
import json
from identity.fixtures import delivery
from lots import scope
from amendment import apply, changes_for, extract_digest

notice = delivery(buyer="works", title="Garden paths", reference="P-11")
key = scope(notice)
binding = dict(source_key=key["source_key"], tenant="east", selector="east")

def receipt(file, sample):
    return dict(url="https://board.example/east/" + file, access="official_link_only",
                observed_at="2026-04-09T15:00:00Z", sha256=sha256(sample.encode()).hexdigest())

issue = dict(id="notice", scope=key, predecessor=None, issued_on="2026-04-01",
             evidence=receipt("original.txt", "Illustrative schedule"), expected=["A", "B"],
             add=[dict(label="Lot " + lot, citation="Table 1, " + lot,
                       deadline="2026-04-30T10:00", emd=9000) for lot in ("A", "B")])
text = """Corrigendum CR-01
Buyer: works
Reference: P-11
Issued: 2026-04-08
Effective: 2026-04-08
Scope: only Lot B
Predecessor: notice
p2 | 7.1 | emd | INR 9000 | INR 8000"""
doc = dict(binding=binding, tender_id=key["tender_id"], text=text,
           receipt=receipt("CR-01.txt", text))
doc["extract_sha256"] = extract_digest(doc)
order = dict(id="deposit", document=doc, processed_at="2026-04-09T16:00:00Z")
panel = dict(invitations=[dict(delivery=notice, events=[issue])], rows=[order],
             as_of="2026-04-10T10:00", known_at="2026-04-10T10:00:00Z")
report = apply(panel)
assert not changes_for(report, key["tender_id"], "A")
assert changes_for(report, key["tender_id"], "B")[0]["after"] == 8000
with Path("private/orders.json").open("x", encoding="utf-8") as stream:
    json.dump(panel, stream)
PY
./tenderctl amendment apply --input private/orders.json --out private/result
```

Read `private/result/amendment-impact.json` on exit zero. Each report needs a
new destination. The CLI refuses repeated JSON keys, symlink inputs and
overwriting an existing report. Use trusted directories with hard-link support.
Keep restricted material, credentials, signed URLs and personal data out.
One UTF-8 JSON file and its sorted JSON serialization with standard spacing
must each fit in 4 MiB.

## Prepare evidence

* Supply 1–16 invitations with exactly one original C033 event each. Use
  distinct tender IDs and full registers without view selectors. Each original
  deadline and opening must use the issuer's local clock. Optional `aliases`
  on an invitation are reviewed entries like
  `{"label":"Group R","lot":"07","citation":"Index, row 7"}`. The caller
  verifies that the original's receipt supports each mapping. A label that
  resolves to two codes is held for review.
* Supply up to 127 `rows`, each with a unique logical `id`, UTC
  `processed_at`, and a `listing`, a `document`, or both. Consolidate separate
  reads of the same order before submission. Exact retries with the same ID
  have one effect. Each known order digest is allowed once across all tenders,
  issuer bindings and URLs. Two different documents at one URL and observation
  time also fail the read. Each extract requires its own `binding`, `receipt` and
  `extract_sha256` as in the example. Use the invitation's scoped source key,
  tenant and selector. The receipt records a static same-origin HTTPS URL,
  UTC observation time, lowercase SHA-256 of the source and
  `access="official_link_only"`. Call `extract_digest(item)` on the reviewed
  item to bind its fields and receipt. Verify the authority, file bytes, link,
  text, scope and citations independently. A checksum detects edits to this
  local copy. The tool cannot authenticate receipts, read PDFs or perform OCR.
* A listing includes `row` such as
  `Corrigendum CR-01 | https://board.example/east/CR-01.txt`. Use
  `visible_at` for a documented UTC publication time and `effective_on` for
  an explicitly listed effective date. The reader checks all known board
  positions for contradictory entries before excluding routine Tender and
  Notice rows. An amendment row alone yields a review candidate. With a document
  attached, both titles, bindings and the official link must match. A directly
  reviewed order needs no listing. Detection delay uses listing receipt
  minus visibility, in seconds and also minutes when integral. It stays
  unknown without both observations. For board-only observations the same
  binding, receipt and literal row yield one candidate. The earliest processed
  row wins, breaking ties by ID. Other local IDs and times appear in
  `duplicate_observations`. Use a consistent one-based `row_number` on all
  rows of a board to distinguish physically separate identical lines. With
  row numbers the position identifies the line within that receipt.
  Conflicting facts or attachments for one line fail the read.
* A document includes `text` and the independently confirmed `tender_id`.
  Use the extract grammar above, one LF-separated line per header or clause
  and up to 16,384 characters and 18 lines. Begin with Corrigendum, Addendum,
  Amendment or Clarification and optionally the exact printed identifier.
  Omission leaves it null. Use `Buyer` for the profile buyer, `Reference`
  for the exact printed invitation reference and `Scope` for one target
  prefixed by `only `. Use Lot, Group, Schedule, Package, Work or Work serial
  and an exact code. Preserve leading zeros. Missing or unresolved issuer,
  tender or target, withdrawn lots and conflicting effective dates go to
  review without changing the lot. Unsupported layouts fail the read.
* Supply `Issued` and `Effective` as YYYY-MM-DD dates. Use this format only
  for confirmed day-level applicability starting on or after issue. Supply
  `Predecessor` as the ID of the previous applied event for this lot,
  initially the original event ID. Optional `Sequence` accepts a positive
  decimal up to 99999 or Roman I through X. An Addendum with a Roman number
  in its title also supplies the sequence. Numbers must increase per lot.
  Optional `Supersedes` must identify the current amendment for each changed
  field. For a clarification use `Statement: No date changes.` or
  `Statement: No fields changed.` without clauses or predecessor links.

## Record old and new values

Each clause has five cells separated by ` | `. Supply a one-based page
prefixed with p, the clause reference, the field, the previous value
and the new value. A BOQ has a sixth cell. Use one clause per field.

| Field | Example |
| --- | --- |
| deadline | `p1 \| 3a \| deadline \| 2026-04-30T10:00 \| 2026-05-04T10:00` |
| opening | `p1 \| 3b \| opening \| 2026-05-05T10:00 \| 2026-05-05T16:00` |
| emd | `p2 \| 7.1 \| emd \| INR 9000 \| INR 8000` |
| specification | `p5 \| A.2 \| specification \| Steel \| Brass` |
| eligibility | `p6 \| 9 \| eligibility \| Three years \| Two years` |
| boq | `p7 \| 12 \| boq \| rates1 \| rates2 \| https://board.example/east/rates2.xlsx` |

Use exact prior spelling for times and clauses. Deposits require whole INR
with explicit currency on both sides. BOQ replacements require a starting
`extra.current_boq` pointing to a C033 BOQ document on that lot. Give each
replacement a fresh ID and static issuer URL. Old references remain in the
tree. Each order must actually change a field. A repeated unchanged value
does not enter the summary. Orphaned, competing, stale or cyclic revisions
fail the read. Multi-lot orders require separate review. This format assumes one
targeted order per document.

## Read the projection

Use `as_of` for the issuer-local cutoff and `known_at` for independent UTC
knowledge. Use YYYY-MM-DDTHH:MM with optional seconds for all local times
and UTC with seconds and a trailing Z for observations and processing.
An invitation needs its profile, processed identity and original receipt
available by the cutoff. Each correction needs processing by that time and
effective day reached on the issuer clock. Input row order does not decide
precedence. Inspect `warnings`, `review_required` and each lot tree's
warnings before relying on a result. A held row has no projected changes.
Its input claims remain visible for review.

Each invitation includes a C033 `tree`, per-lot `current_sources` and
`windows` for schedule arithmetic. Confirm actual availability, withdrawals
and cancellations separately. Use `changes_for(report, tender_id, lot)`
to check a lot history and read ordered corrections with their page,
clause, prior event, source and receipt. Each candidate's `summary`
describes only supported changes. Keep the approved inputs for independent
verification. The output grants no publication or retrieval rights.

## Run checks

```sh
python3 -B -m unittest discover -s amendment/tests
./tenderctl amendment apply --case C035.16 --out private/pair
./tenderctl amendment apply --case P035.26 --out private/delay
./tenderctl amendment apply --case all --out private/examples
```

Each P035.01 through P035.26 yields a separate `amendment-impact.json` under
its case directory. C035.16 runs P035.16 and P035.17. Later C selectors
advance by one. The default root is `evidence/amendment-apply`. Each example
checks independent expected facts, a deliberate error and a fresh replay.
