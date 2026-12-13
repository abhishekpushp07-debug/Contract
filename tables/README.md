# Reconstruct a private schedule from PDF regions

Use Python 3.11+ on Linux with trusted local storage and hard links. The
caller supplies the original bytes and review evidence. The decoder runs
the [PDF reader](../pdftext/README.md) and checks consistency. Independently
authenticate the publisher, tenant, source, review authority, clock and
permissions to read and retain each document. Keep inputs and reports
private, exclude sensitive information and enforce expiry and deletion.
This offline preview grants no download, publication or redistribution rights.

## Compare two pages against manual labels

Run from the repository root with fresh paths. This example draws a PDF with
fictional review evidence. A merged heading covers the unit and deposit.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from tables import build_table
from tables.fixtures import grid, request

heading = [["Package", "Bid security", None], [None, "Unit", "EMD"]]
merges = [(1, 1, 2, 1), (1, 2, 1, 2)]
first = grid(heading+[["C-4", "INR", "₹1,325"], ["A-6", "USD", "12.50"]], merges=merges)
second = grid(heading+[["C-1", "INR", "₹4,610"]], merges=merges, left=30,
              top=580, widths=[115, 123, 180], above=["Continued from page 1"])
saved = request([first, second])
report = build_table(saved)
assert report["preview"]["gaps"] == []
assert [(r["page"], r["package"], *r["values"][1:]) for r in report["rows"]] == [
    (1, "C-4", "INR", "₹1,325"), (1, "A-6", "USD", "12.50"), (2, "C-1", "INR", "₹4,610")]
with Path("private/schedule.json").open("x", encoding="utf8") as f:
    json.dump(saved, f, ensure_ascii=False, sort_keys=True)
PY
./tenderctl tables build-table --input private/schedule.json --out private/schedule
python3 -B - <<'PY'
import json
from pathlib import Path
from tables import reopen, validate

data = json.loads(Path("private/schedule.json").read_bytes())
table = json.loads(Path("private/schedule/tables-decision.json").read_bytes())
assert validate(data, table)
row = table["rows"][2]
head = table["headers"][row["header"]-1]
j, = [i for i, c in enumerate(head["columns"]) if c["role"] == "deposit"]
assert head["columns"][j]["parent"] == "Bid security"
cell = table["cells"][row["cells"][j]-1]
opened = reopen(data, cell["locator"])
assert opened["page"] == 2 and opened["box"] == [268, 484, 448, 516]
print(row["package"], opened["text"], opened["runs"])
PY
```

The synthetic `grid(matrix)` helper takes one row per inner list. Use strings
to keep precision and `None` for blanks. Each merge specifies one-based row,
column, row span and column span. Covered slots must be blank. Optional
`left`, `top`, `widths`, `height`, `above`, `below`, `ruled` and horizontal
`offsets` by one-based row and column control placement. Allow enough space
for each run. `request(pages, start=1)` builds the PDF with optional cover
leaves before the selected pages. All PDF reader limits apply.

## Caller contract

`tables.build_table(regions)` and the CLI accept the same UTF-8 JSON object.
Provide a regular file with unique keys, at most 4 MiB both on disk and in
sorted JSON. The CLI writes one private report and refuses to replace a file.

* Give `source` and `hash` as for the PDF reader. Supply one verified source
  routing request, including the applicable reader grant and any completed
  review receipts, and the 64-character lowercase SHA-256 of its PDF. The
  reader rechecks the original transfer, inspection and page permissions.
  Lot labels inside a schedule are transcriptions within that source. They
  cannot change document scope or establish identities across documents.
* Use `regions` for a list of one to twelve consecutive physical pages, one
  selection per page for a single logical table. Each entry has one-based
  `page` and `box` in PDF points, ordered left, bottom, right, top. Include
  all relevant headings, rules, counts, continuation markers and footnotes.
  Make separate requests for unrelated tables. The caller is responsible
  for selecting the complete, relevant area.
* Optional `schema` selects V2 by default. V1 omits row spans and rejects
  any vertical merge. On unedited V2 requests, `compare_v1=true` also
  decodes a V1-compatible selection into `previous`. Retain the exact
  request with each report. `validate(request, report)` replays it and
  checks every field, including schema, row order, source scope and types.
* Optional `ocr` holds up to 256 independently authorized observations.
  Each needs `scope_id`, `page`, `span` (native run ID), matching `text`
  and observed PDF `box`. Use the scope and IDs of the checked PDF page.
  This comparison requires an OCR grant. A shift outside the native cell
  disputes the affected cells, including any destination. The decoder
  cannot authenticate OCR evidence, run OCR or recover image-only tables.
* Optional `edits` holds up to 64 attributed annotations. For each, supply
  the exact original cell `locator`, original `before`, proposed `after`,
  `reviewer` identifier, `reason` and `at` in UTC with seconds and Z.
  A review grant must cover the annotation and observation. Use one edit
  per populated, unqualified amount, deposit, fee, rate, quantity or
  description on a clear item row. Original text and values remain intact.
  The proposed `reviewed_value` and `audit` retain the source. Edited rows
  require further review. Keep prior evidence independently for history.

## Interpret the report

Cell, row, header and occurrence IDs start at one. Use the row's `header`
and `occurrence` to find the physical parent and leaf cells used on that
page. Each position of `values` and `cells` corresponds to the same
position in the header's `columns`. Consult the full column, including
`parent` and `package`, for side-by-side groups. Row-level `package` can
be null. Preserve textual numbers, currency marks, units and exact labels.
A blank cell has null text. A disputed reading can have original text and
a null value. Inspect `issues`, `unresolved`, `qualifiers` and `notes`.

`reopen(request, locator)` re-reads the selection and validates its complete
source reference. Use its page and box to highlight the original cell in
an authorized viewer. Individual runs retain PDF and displayed coordinates,
glyph bytes, stream ID and byte offsets. A joined description also points
to its continuation cells in `fragments`. Opening a cell shows just that
physical region. The decoder never follows links or launches a viewer.

`preview.included` lists readable row IDs, including any units and subtotal
rows. `qualified` flags linked notes, and `gaps` lists observed uncertain
rows. `counts` compares item rows to an optional printed “Total rows: N”.
A missing row with unknown position produces a count warning. The preview
stays unverified even when the status is `candidate`. Check every warning
and the original before using any amount.

## Limits and tests

Only unrotated text pages and upright body runs within the crop are
supported. Each table has 2–16 columns, up to 64 physical rows per page
and 2,048 cells overall. Straight ruled frames must close. Missing shared
edges must form rectangular merges. Unruled tables need at least two
aligned, fully populated bands with separated gutters. Their confidence
is a layout heuristic. The decoder rejects ragged inference and cannot
distinguish every well-aligned paragraph from a schedule.

Use English leaf labels, at most one parent level, and repeat the leaf
headings on each selected page. Explicit package or lot headings may
change. A missing continuation marker leaves an inference warning.
The supported split-row join needs a printed “continued from N”, a
matching serial with “(cont.)”, an incomplete prior description, matching
scope and no new financial values. Other split cues may require manual
review. Only package cells propagate vertically. Footnotes use adjacent
trailing asterisks and a unique matching marker below the same table on
the same page. Images, complex layouts, ambiguous headers, altered PDF
text layers, unmarked splits and notes outside the selection require
separate review. The report cannot establish document completeness.

```sh
python3 -B -m unittest discover -s tables/tests -v
./tenderctl tables build-table --case P054.23 --out private/highlight
./tenderctl tables build-table --case C054.05 --out private/spans
./tenderctl tables build-table --case all --out private/examples
```

Each original case writes `P054.nn/tables-decision.json`. The default
root is `evidence/tables-build-table`. C054.05 selects P054.05 and P054.06.
Later C numbers select the following P number. The saved `fixture` can be
passed directly to `build_table`.
