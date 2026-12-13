# Compare two reviewed document revisions

Use Python 3.11+ on Linux with local time zone data. This private reader
compares documents within one invitation and lot. Keep the originals and
reports in a protected directory. The caller checks issuer identity, access,
revision order, completeness, the relevant amendment and all citations
independently. A successful comparison establishes consistency of the supplied
evidence. It cannot authenticate the publisher or decide which terms apply.
No request, message, download or publication is made.

## Trace the quantity across a change of format

Run from the repository root in a fresh private directory. These two examples
reconstruct the quantities and locations in the [sample archive](../data/sample.json)
with synthetic files, fictional register entries and illustrative permissions.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from diffing import Differ
from diffing.tests.examples import academic, walkway

jobs = {
    "footings": academic("NLSIU/RFP/2024-25/010/BUILDINGS"),
    "steel": walkway("NLSIU-44044/10/2022-PRMT"),
}
for name, panel in jobs.items():
    with Path("private", name+".json").open("x") as file:
        json.dump(panel, file, sort_keys=True)
    differ = Differ(panel["old"], panel["new"])
    result = differ.compare(panel["old_hash"], panel["new_hash"])
    event, = result["pairs"][0]["changes"]
    for side in ("before", "after"):
        row = event[side]
        print(event["subject"], row["quantity"], row["raw_unit"], row["locator"])
PY
./tenderctl diffing compare --input private/steel.json --out private/reading
python3 -B - <<'PY'
from pathlib import Path
import json
from diffing import validate

panel = json.loads(Path("private/steel.json").read_bytes())
report = json.loads(Path("private/reading/diffing-decision.json").read_bytes())
assert validate(panel, report)
change, = report["pairs"][0]["changes"]
assert change["before"]["locator"]["page"] == 3
assert change["after"]["locator"]["cell"] == "G63"
assert change["details"]["delta"] == "+9"
PY
```

| Item | Earlier evidence | Later evidence |
| --- | --- | --- |
| C1 | Civil + Structure BOQ!E206, 560 Cum | BOQ TO SEND!D200, 590 Cum |
| SS-6.10 | PDF page 3, 8 MT | BOQ!G63, 17 MT |

The steel example compares the exact printed unit MT. Check the upstream unit
warning and the two unselected PDF pages before relying on the change. The
reader makes no unit conversion for MT.

## Supply offline evidence

Use `diffing.replay(panel)` or `diffing.compare(**panel)`. A panel has
`old`, `new`, `old_hash` and `new_hash`. It may also include `version`,
`previous` and `order`. For repeated calls, construct a `Differ` with
the two packets and any optional values, then call its two-hash method.

* Each packet contains a short plain-text `citation`, a reviewed boolean
  `complete` and one to eight distinct attachments in `files`. Each file has
  its lowercase `sha256` and a full [ingestion request](../ingestion/README.md)
  in `source`. Use detector B and supply one reviewed copy per request, a
  single named manifest reference with matching filename, the original
  transfer, the checklist and current reader permissions. Give a PDF BOQ
  its [table regions](../tables/README.md) in the file's `regions` member.
  For a workbook or a clause PDF omit this member. Use the same assessment
  time for all files. A complete packet must include all active documents
  listed by the supplied inventories.
* Use `diffing.packet_hash(packet)` on each side. One file uses its original
  SHA-256 directly. For several files the hash commits to their ordered
  list of digest strings in standard Python JSON with default spacing.
  The reader verifies each file against the transfer and keeps separate
  evidence digests. File order alone never pairs documents.
* An optional [linked order](../linking/README.md) must name the same
  founding invitation and one lot, with an assessment by the comparison
  clock. Its reviewed Body transcription carries `payload.old_hash` and
  `payload.new_hash` plus one or both of `effective_on` (YYYY-MM-DD)
  and `replaces` (an object with the unique printed `before` and `after`
  labels). This reader handles one such edge per comparison. It keeps the
  order's effective date separate from issue and discovery dates. The
  absence of an explicit effective date leaves it unknown.
* The default comparator is v2. To preserve the v1 wording-only clause
  classifications, replay the same panel with `version="v1"` and pass that
  complete decision to v2 as `previous`. The prior reading is rebuilt
  and checked before inclusion. Keep the original reports separately.

## Interpret the changes

Review `pairs`, their warnings, and `review` even after a zero exit.
Pair and change indexes start at zero. An explicit replacement takes
precedence, then [record identity](../versions/README.md) including role.
If identifiers differ, only a role unique in both packets can pair the
files automatically. Review any such candidate. The operation compares
the selected copies without choosing a current edition. Identical hashes
skip semantic extraction. Check for rename and URL events separately.
Encrypted, unsupported or unpermitted readings can produce an unreadable
pair. Invalid or inconsistent evidence can reject the whole comparison.

* [Clause evidence](../clauses/README.md) includes the decoded original
  passage, section ID, physical page citations, context IDs and warnings.
  Reopen the section with `clauses.open_section(dict(source=file["source"],
  hash=file["sha256"]), section_id)`. Matching uses explicit numbering
  within a printed container. Ambiguous candidates stay grouped. Repeated
  margins with unchanged text and multiplicity remain available separately.
  Insertions require a unique ordered subsequence of indexed body text.
  Scans, graphics, reflows and duplicate pages can prevent detection.
* Whole English clauses support simple ₹ or INR amounts with ungrouped
  digits, lakh or crore, experience in years, submission methods and ISO
  due dates. Only exact integer ratios are shown. Other wording receives
  review. Whitespace folding preserves punctuation. Review qualifications
  and exclusions against the complete documents.
* [BOQ readings](../boq/README.md) cover ordinary items by package and
  schedule code including SOR year, or by exact serial and specification
  when no code is available. A missing item requires a complete opposing
  inventory to count as an addition or removal. Check reused identifiers,
  omitted sheets, cover rows, notes, formulas, adjustments and unsupported
  units separately. Item excerpts are reader previews. The original
  cells and locators retain the evidence for each printed value.
* A critical event flags potential material impact for review. A null
  `material` leaves that question open. `digest` shows up to five entries
  with issuer register links. Excerpts over 256 characters and ambiguous
  alternatives require opening the referenced change. Treat all strings
  and links as untrusted. A register citation conveys no retrieval rights.

## Limits and verification

Use regular UTF-8 JSON with unique keys up to 4 MiB on disk and in
sorted-key serialization. Each reading supports up to 512 BOQ items.
Expanded pairs per comparator are capped at 16 MiB. The underlying
reader limits still apply. Use a trusted local filesystem supporting
hard links. The CLI rejects symlink inputs and existing outputs.

```sh
python3 -B -m unittest discover -s diffing/tests -v
./tenderctl diffing compare --case P064.17 --out private/cell
./tenderctl diffing compare --case C064.03 --out private/aliases
./tenderctl diffing compare --case all --out private/examples
```

The default root is `evidence/diffing-compare`. Each P064.01 through
P064.26 gets its own `diffing-decision.json`. C064.03 runs P064.03 and
P064.04 together. Later C numbers advance by one. Each proof checks
specific expected facts, rejects an altered decision and replays the
serialized fixture. Pass the saved `fixture` directly to `diffing.replay`.
