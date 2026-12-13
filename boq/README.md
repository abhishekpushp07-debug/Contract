# Inspect a bill of quantities

Use `boq.read_items(schedule)` for a private offline reading. A package cover
can quote one job even when the annex contains many separate quantities.
Read the cover alongside its detail and check the adjustment rows before
using any amount. The reader never adds the cover to the annex.

## Try a small example

Run from the repository root on Linux with Python 3.11+, time zone data and
a private filesystem supporting hard links. The examples generate fictional
source bytes and review evidence locally.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from boq import read_items
from boq.fixtures import book, edition, line, schedule, table

bill = book([
    line("1", "H/8", "Tile backing", "sq.m", 20, "2.50", 50),
    line("2", "H/9", "Tile finish", "m²", 20, 6, 120),
    [None, None, "Subtotal", None, None, None, 170],
    [None, None, "Adjustment", None, None, None, -5],
], cover=["Surface work", 1, "Job", 165], name="Annex")
second = table([["7", "Kerb", "m", "5", "3", "15"]], lot="B")
panel = schedule(edition(bill, second, revision="R2"))
with Path("private/boq.json").open("x", encoding="utf-8") as stream:
    json.dump(panel, stream, sort_keys=True)
report = read_items(panel)
a, b = report["editions"][0]["files"]
package = a["packages"][0]
assert package["cover"]["raw_unit"] == "Job"
assert package["totals"]["item_count"] == 2
assert package["totals"]["before_adjustment"] == "170.00"
assert package["totals"]["after_adjustment"] == "165.00"
assert b["packages"][0]["rows"][0]["cells"]["rate"]["locator"]["page"] == 1
PY
./tenderctl boq read-items --input private/boq.json --out private/reading
python3 -B - <<'PY'
import json
from pathlib import Path
from boq import validate

panel = json.loads(Path("private/boq.json").read_bytes())
report = json.loads(Path("private/reading/boq-decision.json").read_bytes())
assert validate(panel, report)
print(report["export"]["effective_revision"], report["export"]["chosen_sha256"])
PY
```

## Caller contract

Supply UTF-8 JSON with distinct keys. The 4 MiB limit applies on disk and
after serialization with sorted keys. The CLI rejects symlink input files
and existing output files. Keep the input, reports and directories private.
Treat text in a report as untrusted data, including formulas and previews.
The reader runs no formulas, macros or network requests. It grants no
retrieval or publication rights.

* `editions` contains one to four entries in issuer order. Each needs a
  unique `revision` code, a plain-text `citation` of up to 256 characters,
  a boolean `complete` and one to eight `files`. Name the chosen code in
  `effective_revision`. Verify authority, dates, revision order, completeness,
  applicability and access independently. These are caller assessments.
  The output checks consistency and cannot authenticate a publisher.
* Each file has the original byte `sha256` and exactly one of `workbook`
  or `pdf`. Supply the full reviewed [workbook request](../workbook/README.md)
  with `file` and `manifest`, or the full [PDF table request](../tables/README.md)
  with `source`, `hash` and `regions`. The embedded request must permit
  reading a reviewed BOQ copy. The parser replays each reader and checks the
  [lot register](../lots/README.md) in the review checklist. It requires an
  active lot, one file per lot and matching tenant, source and invitation.
  Keep the same lot and document identities in each edition. Check each
  recorded grant and capture with the original issuer.
* The report retains source hashes, document and lot revisions, reader
  evidence and per-cell locators. Workbook cells carry sheet, part and
  address. PDF cells carry page and rectangle with original runs. Use
  `tables.reopen(file["pdf"], locator)` to check a selected region.
  Each exported entry points into its edition by lot, package and row IDs.
  The chosen hashes follow file order. A quoted revision is independent
  of observation order and document or lot revision identifiers.

## Supported layouts and checks

* A workbook needs one visible detail table and optionally one visible
  cover table on another sheet. Use one header row per table, with no
  merged or hidden rows or columns. A PDF requires one unedited V2
  selection with a flat header. Ambiguous cells, unhandled qualifiers
  and unsupported layouts can reject the input. Reader limits still
  apply. Each table is limited to 2,048 body rows and 4,096 characters
  per interpreted cell. Expanded file readings together are limited to
  32 MiB of sorted JSON.
* Use `Serial`, `Description`, `Unit`, `Qty` and at least one of `Bidder rate`
  or `Amount`. Optional columns are `Code`, `Alternative to`, `Parent`,
  `GST`, `Convert to`, `Lot` and `Package`. See `evidence.LABELS` for aliases.
  The cover header uses `Package cover`, `Qty`, `Unit`, `Amount` and
  optionally `Lot` and `Package`. Any printed lot must match the reviewed
  code. Use an exact code on each row when grouping by package, including
  each cover. Omitting this column puts the schedule in a single unnamed
  group within its lot.
* The scope check rejects inconsistent or ambiguous printed lot claims in
  worksheet names and rows, covers, PDF titles and cells, and attachment
  names and references. It checks English labels such as “Lot B”,
  “Lot No. B” and “Lot-B” against the exact reviewed code, preserving case
  and zeros. Use a single lot per attachment. Ambiguous mentions, even
  in prose, can require separate review. Independently check non-English
  headings, embedded images and unusual label or layout conventions.
  PDF scope review covers all authorized text pages in the attachment,
  including headings outside selected rectangles, up to 12 pages in all.
  Omitted pages or text outside the selection prevent an inventory
  completeness claim and withhold totals.
* Use a section line such as “Section 5 Stonework” in the description.
  A following “5.2” is a child of section 5. Explicit parents need one
  prior match on the same page or sheet. Alternatives need one matching
  base serial in the same group. Enter “Note 7” in GST and a separate
  description “Note 7 GST excluded” or “Note 7 GST included”. Review
  unlinked instructions separately. The reader computes no tax.
* Use literal quantities, rates and amounts with a decimal point and
  up to 18 integer and 9 fractional digits. Monetary text can start with
  ₹. Numeric workbook cells support General and simple zero masks when
  no rounding is needed. Blank bidder cells remain unquoted. Missing
  cells and unverified formula results remain unknown. A literal solid
  ARGB fill is evidence only. Units keep the original spelling alongside
  recognized aliases. No density or conversion rate is inferred.
* `computed` is quantity times rate for an individual item. Package totals
  use exact decimal INR. Label a whole-package pre-adjustment subtotal
  “Subtotal” and enter each adjustment as a separate “Adjustment” row
  with a signed amount. The cover records the adjusted amount. Totals
  stay null for partial schedules, pricing alternatives, provisional sums,
  duplicate serials, source warnings, unsupported values and mismatches.
  Check `issues` on every row and `warnings` on the file and totals.
* Comparisons cover adjacent editions and ordinary item rows. Read
  adjustment, note and cover records separately. Within the same lot
  and package the reader matches a unique schedule code including any
  printed SOR year. Without a code it requires both the exact serial
  and specification. A changed identifier can appear as an addition
  and removal. Review these and any reused codes. Repeated keys require
  review. An absence is conclusive only when the absent side has a
  complete inventory. A quantity delta requires matching recognized
  units. No physical row number serves as an edition match.

## Replay the examples

```sh
python3 -B -m unittest discover -s boq/tests -v
./tenderctl boq read-items --case P056.09 --out private/rate
./tenderctl boq read-items --case C056.06 --out private/units
./tenderctl boq read-items --case all --out private/cases
```

The default root is `evidence/boq-read-items`. Each P056.01 through P056.26
gets its own directory and `boq-decision.json`. C056.06 runs P056.06 and
P056.07 together. Later C numbers select the next P number. Each example
checks independent facts, rejects a specific defective reading and replays
the serialized fixture. Pass the persisted `fixture` directly to `read_items`.
