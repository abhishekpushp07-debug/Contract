# Find document roles in a lot

This offline classifier reads current, reviewed copies through the
[C041 manifest](../manifest/README.md). One file may have several supported
roles. A spreadsheet needs a priced item table to support a BOQ. The result
is a private review aid. The caller verifies the publisher, source material,
rights, completeness of copies and accuracy of human audit labels. The
operation grants no fetch, download or publication permission.

## Run a private example

From the repository root, use Python 3.11+ with an IANA time-zone database.
This example prepares a fictional Group 2 invitation, a two-page PDF and a
certificate workbook. The portal calls the workbook a BOQ.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from pathlib import Path
import json
from documents.fixtures import pdf, workbook
from manifest import discover
from manifest.fixtures import BASE, detail, invitation, review

manifest = dict(invitation=invitation(), select="2", details=[detail(
    ("NIT", "Group 2 | file=volume.pdf | url=" + BASE + "volume.pdf"),
    ("BOQ", "Group 2 | file=checks.xlsx | url=" + BASE + "checks.xlsx"))])
volume = pdf(["Notice Inviting Tender"], ["Particular Conditions of Contract"])
certs = workbook(("Eligibility", [["Certificate"], ["Turnover"], ["Prior work"]]))
docs = discover(manifest)["documents"]
manifest["reviews"] = [review(docs[0], retrieved=True, contents=volume),
                       review(docs[1], retrieved=True, contents=certs)]
panel = dict(manifest=manifest, processed_at="2026-04-08T14:00:00Z")
with Path("private/copies.json").open("x", encoding="utf-8") as dest:
    json.dump(panel, dest)
PY
./tenderctl documents classify --input private/copies.json --out private/roles
```

Read `private/roles/document-role.json` after exit code zero. The first
document has `nit` and `specific_conditions` with separate page citations.
The second has `eligibility_annexure`, `pricing_boq_supported` false and a
`portal_role_conflict`. Its document ID goes to the `review_queue`.

For your own panel, supply the full manifest **input** and the classification
time `processed_at` in UTC seconds ending in Z. Use the original approved
review and retrieval receipts. The example helpers create synthetic data.
They cannot verify the identity of a real document. The classifier replays
manifest discovery before using any body. Keep credentials, temporary links,
personal information and unapproved or restricted contents out of the input.

```python
import json
from pathlib import Path
from documents import classify, validate

source = json.loads(Path("private/copies.json").read_bytes())
report = classify(source)
saved = json.loads(Path("private/roles/document-role.json").read_bytes())
assert validate(source, saved) == report
```

The API rejects inconsistent scope, clocks, receipts and audit references.
`validate` replays the entire decision against the supplied source before
returning a fresh copy. It rejects an edited report. Only current
`verified_retrieved` copies on non-withdrawn lots enter content analysis.
Missing, failed, restricted and superseded documents remain visible with
their manifest state, route where available and a review warning.

## Interpret a result

* `roles` lists distinct supported purposes in source order. A document can
  carry both a tender notice and conditions. Search by membership in this
  list. Check `needs_review` even when `status` is `supported`.
* `evidence` retains each matching heading, title block or table sample,
  the content digest and retrieval time. Coordinates start at one.
  `meeting_at` uses an explicit `Meeting: ` line in UTC on a minutes page.
  An absent meeting time stays absent.
* `candidates` lists purposes suggested only by contents entries or an
  exact recognized Hindi filename stem. The original title remains in
  evidence. Filename evidence points to the issuer's `reference_id`. An
  unsupported form goes to review with status `unknown`. A false
  `pricing_boq_supported` means the available evidence did not establish
  a pricing BOQ. It makes no claim that missing pages contain no prices.
* `manifest_role` keeps the earlier label interpretation separate. Issuer
  labels and filenames remain under `references`. Join their evidence
  source IDs to `sources` for the scope, URL, digest and original clocks.
  `conflicts` records a recognized label inconsistent with supported
  roles. Check `manifest_warnings` for discovery issues.
* Optionally give an `audit` array with one independent review per sampled
  document. Each needs `document_id`, `revision_id`, the current copy's
  `sha256`, a nonempty list of distinct `roles` and a plain `citation`.
  Use the codes in [the role vocabulary](classify.py). An exact set match
  earns one correct document, regardless of role order. Unknowns and
  disagreements count in the denominator. With no sample, accuracy is null.
  A sample fraction describes only its reviewed documents.

## Supported layouts and limits

Use trusted, reviewed copies with simple layouts. The
[readers](readers.py) enforce a narrow grammar. An unrecognized layout
goes to review without partial content findings. No OCR, rendering,
arbitrary prose interpretation, macro execution, formula calculation,
external refresh or general file safety assessment is provided.

* In plain UTF-8, separate pages with form feeds. In PDF 1.x the supported
  subset uses LF lines, a classic single cross-reference table, flat
  pages, a base Type 1 font and one uncompressed stream per page with
  one ASCII literal per `Tj` line. See [pdf](fixtures.py) for the exact
  object and text syntax. Complex and encrypted PDFs require separate
  inspection. Use at most 128 pages, 4096 lines and 1024 characters a line.
* Give a complete heading on the first line of each page or use a
  `Section: ` prefix on a new line. Matching folds case and whitespace
  while preserving originals. `Title block: Site Plan` supports a drawing.
  A `Contents` or `Table of Contents` page gives one candidate title per
  line, optionally with dot leaders and page number. Numeric filenames
  and extensions supply no role. The recognized localized stem is
  `संक्षिप्त निविदा सूचना`.
* XLSX support covers the minimal OOXML parts produced by
  [workbook](fixtures.py). Use visible worksheets, explicit contiguous
  coordinates from A1, inline strings and simple numeric cells. Shared
  strings, style parts, hidden sheets and formulas are outside this
  grammar. ZIP members must be unique, stored or deflated, at most 20
  parts, each up to 512 KiB, together up to 1 MiB expanded. Use at most
  16 sheets, 1024 rows per sheet, 26 columns and 512 characters per cell.
  A table needs headers for item, quantity and rate and at least one row.
  Every item needs a description and positive quantity and unit rate.
  The worksheet name must also indicate a pricing purpose such as BOQ,
  quantities, rates or a price schedule. The classifier checks each sheet
  separately. Historical, performance and qualification headings or
  indications of earlier contracts in a work item withhold BOQ support
  for that table. A separate current schedule can still qualify. For
  recognized installation and service tasks, a buyer supplying materials
  describes the equipment. The classifier keeps those tasks distinct from
  delivery records for earlier contracts. These checks recognize a limited
  vocabulary. Review unfamiliar wording,
  since the table structure alone cannot distinguish every past contract
  from an offer.
* Input must be a regular UTF-8 JSON file with unique keys, up to 4 MiB
  both on disk and serialized with sorted keys and standard spacing.
  Manifest limits apply, including 512 KiB per reviewed copy. At most 256
  content matches per document and 512 audit records are accepted.
  Keep untrusted source text and results private. Use separate destinations
  on a trusted POSIX filesystem with hard links. Existing results are
  protected against concurrent overwrite.

## Reproduce the synthetic checks

```sh
python3 -B -m unittest discover -s documents/tests
./tenderctl documents classify --case C042.15 --out private/pair
./tenderctl documents classify --case P042.26 --out private/audit
./tenderctl documents classify --case all --out private/examples
```

Each P042.01 through P042.26 writes one `P042.nn/document-role.json`
with source, expected facts, decision, targeted mutation and deterministic
replay. C042.15 selects both P042.15 and P042.16. Later C selectors shift
by one. The default output root is `evidence/documents-classify`.
