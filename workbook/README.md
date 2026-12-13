# Inspect a private workbook

`workbook.inspect_sheets(blob)` reads an already authorized Python `bytes` object
in memory or a single reviewed [routing request](../ingestion/README.md).
The bytes interface is for a trusted operator who already has permission to
inspect the entire local file, including hidden data and embedded parts. It
records the workbook digest, sets `source` to null and cannot check provenance
or review scope. Use the reviewed interface when attributing a result to a
source, tenant, tender or lot.

Keep the input and snapshot private. A replay checks the supplied evidence
for consistency. The caller must authenticate the publisher, review, capture,
access rights and any time claims independently. The reader provides no
download or publication rights. It never recalculates formulas, follows
links, starts programs, refreshes data or executes embedded content. Output
can contain sensitive formulas, URLs and original macro bytes. Supply only
authorized non-sensitive examples, keep independent content screening in
place and treat every field as untrusted data.

## Try the reader

From the repository root use Python 3.11+ on Linux with a private filesystem
supporting hard links. This example creates fictional evidence. The blank
cache remains unknown even though the other sheet records a rate.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from workbook import inspect_sheets
from workbook.fixtures import num, package, reviewed, row, sheet

summary = sheet(row(4, '<c r="B4"><f>Rates!D8*2</f></c>'))
rates = sheet(row(8, num("D8", "43.75")))
body = package([("Summary", "visible", summary), ("Rates", "hidden", rates)])
book = inspect_sheets(body)
assert book["source"] is None
assert book["sheets"][1]["state"] == "hidden"
assert book["sheets"][0]["cells"]["B4"]["value"] is None
with Path("private/workbook.json").open("x", encoding="utf-8") as stream:
    json.dump(reviewed(body, "Schedule.xlsx"), stream, sort_keys=True)
PY
./tenderctl workbook inspect-sheets --input private/workbook.json --out private/reading
python3 -B - <<'PY'
import json
from pathlib import Path
from workbook import validate

panel = json.loads(Path("private/workbook.json").read_text())
report = json.loads(Path("private/reading/workbook-decision.json").read_text())
assert validate(panel, report)
entry = report["sheets"][0]["cells"]["B4"]
assert entry["formula"] == "=Rates!D8*2" and entry["cache"] == "absent"
assert entry["value"] is None and not entry["blank"]
assert entry["evidence"]["sha256"] == report["sha256"]
print(report["source"]["tenant"], report["warnings"])
PY
```

## Caller evidence

The CLI and `workbook.replay(panel)` take a JSON object with `file` and
`manifest` as in C051. Use UTF-8, unique keys and at most 4 MiB both on
disk and after sorted-key serialization. Submit one file with exactly one
observation, decision and queued offline job for `workbook` or
`legacy_workbook`. A missing, stale or mismatched review cannot produce
a snapshot. The exact bytes must match the verified transfer. Inspect
`source` for tenant, lot, source, document, capture and review references.
Use a fresh output directory. The CLI writes a new `workbook-decision.json`
with no replacement even when callers race. Check `status` after a zero exit.

For a comparison supply `{"before": first, "after": second}` where each
value is a complete independently reviewed request. Both must refer to the
same source, tenant, tender, lot, document, role and filename. Both versions
are retained with their own digests. `cell_changes` compares recorded cell
fields by exact sheet name and coordinate, excluding the per-file evidence
locator. A missing side is null. Added and removed sheets are listed.
Changes to formatting metadata outside the cell, row movement and sheet
renaming need separate interpretation. The comparison makes no claim about
version precedence. Use `validate(panel, result)` to check the complete
decision by replay. It also accepts a raw bytes input for unscoped reports.

## Reading the snapshot

* `sheets` is in workbook order. Each entry retains its name, visibility
  state, package part, part digest and sparse `cells` keyed by A1 reference.
  Every cell locator includes the original workbook SHA-256, sheet name,
  exact part and cell. Only recorded coordinates exist. A recorded blank has
  `blank=true` and null value. Merged ranges do not create cells.
* `raw` is the XML value text, preserving decimal precision, string indexes
  and cache spelling. `value` resolves shared or inline text and booleans,
  uses JSON integers for integer lexemes, and keeps decimal and scientific
  numbers as exact strings. Shared and inline text escapes such as `_x000D_`
  decode once per text run. When this changes the text, `escaped_text`
  retains the original spelling after XML parsing. Unpaired surrogate escapes
  reject the input. Read `type` alongside `value`. A text value beginning
  with an equals sign is still text. Source errors are preserved.
* `formula_text` preserves the recorded expression. `formula` includes an
  equals sign for presentation. A recorded result has `cache="supplied"`
  and is unverified even in automatic mode. A missing or empty value has
  `cache="absent"` and null result. A supplied numeric zero remains zero.
  Shared formula followers retain attributes without reconstructing text.
  Missing calculation settings remain unknown.
* Direct cell styles preserve number format IDs and available codes. Only
  simple zero-based percentage masks and `yyyy-mm-dd` have a derived
  `display`. Selected common date formats also expose the ISO day in
  `date`. The 1900 system is the OOXML default. Check `epoch_declared`.
  Serial 60 in that system has no Gregorian date and serial 0 is ambiguous.
  Fractional time stays in the raw value. Locale, full style inheritance,
  conditional formatting and general Excel rendering are outside this reader.
* Check `protected` together with the cell's direct style lock flag. These
  are recorded settings, never an authorization decision. Column spans stay
  compact. `hidden_in_active_filter` records a hidden row in a declared
  active filter range below its header. The cause of hiding can be ambiguous.
  Filters are never applied to remove rows. Simple qualified named ranges
  resolve to sheet and range. Other expressions remain unexpanded.
* Hyperlinks retain their source reference and target or location. External
  relationships, connection parts and spreadsheet-style external formula
  references are indicators only. Members have digests. Embedded objects
  remain unopened. Recognized macro parts retain their original bytes in
  `raw_b64` for private evidence. An empty warning list cannot certify safety.

## Limits

The [inspection](../inspection/README.md) classic ZIP directory and CRC
checks apply, with at most 100 entries and 4 MiB total expansion per file.
The raw byte input cap is 4 MiB. OOXML uses transitional SpreadsheetML,
a workbook at `xl/workbook.xml`, distinct worksheet bindings, package-root
or simple workbook-relative targets, and standard styles and shared string
locations. Worksheets require increasing explicit row and cell coordinates.
Other formats, ambiguous paths, broken references, invalid XML and resource
overruns can reject the whole input. Legacy support uses C051's bounded CFB
v3 Workbook stream and BIFF8 signature check. Its result is
`status="decoder_unavailable"` and `sheets=null`. There is no legacy cell
decoder or decryption.

Verified ZIP members and the bounded final sparse result stay in memory.
The worksheet reader walks XML events and discards completed row elements.
It commits rows in batches of 200 and records cumulative counts after each
full batch. A shorter tail is accepted only after the sheet closes. A
truncated sheet cannot produce a completed result. Checkpoints are progress
evidence, with no persistent resume feature. Declared dimensions allocate
no grid. Each snapshot allows 120,000 worksheet elements, 20,000 rows,
20,000 cells and 4 MiB of repeated values, formats, formulas and link text.
Worksheet nesting is limited to 32 and XML segments to 1,024 characters.
Metadata XML uses C046's stricter limits. Reviewed jobs also repeat C051's
metadata preflight, which parses each worksheet under its 512 KiB and
16,384-element cap before the streaming cell pass.

## Reproduce the checks

```sh
python3 -B -m unittest discover -s workbook/tests
./tenderctl workbook inspect-sheets --case P055.24 --out private/batches
./tenderctl workbook inspect-sheets --case C055.07 --out private/caches
./tenderctl workbook inspect-sheets --case all --out private/cases
```

Each P055.01 through P055.26 produces one decision in its own folder.
C055.07 selects P055.07 and P055.08. Later pocket numbers select the
following P number. A case checks independent observations, rejects its
targeted regression and replays the serialized `fixture` through
`workbook.replay`. The default root is `evidence/workbook-inspect`.
