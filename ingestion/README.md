# Route saved documents

Use `ingestion.classify(file, manifest)` to decide which reader could handle a
saved representation. A job in the result describes permitted offline work
waiting for a separate worker. This module starts no workers, makes no network
requests and grants no extraction, download or publication rights.

## Example

This synthetic checklist has two references to the same workbook. One calls
it a PDF. Run from the repository root on Linux with Python 3.11+, a time-zone
database and a private local filesystem supporting hard links.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from inspection.fixtures import workbook
from ingestion.fixtures import example, joint
from ingestion import classify

body = workbook(("Finance", "Annexure"))
first, second = joint([("SBD", "sbd", body, "SBD.pdf", None),
                       ("BOQ", "boq", body, "Estimate.xlsx", None)])
first.update(declared_mime="application/pdf")
saved = example(first, second, readers=["workbook"])
report = classify(first, saved["manifest"])
assert report["decisions"][0]["reader"] == "workbook"
assert report["artifacts"][0]["display_names"] == ["SBD.pdf", "Estimate.xlsx"]
with Path("private/routing.json").open("x", encoding="utf-8") as stream:
    json.dump(saved, stream, sort_keys=True)
PY
./tenderctl ingestion classify --input private/routing.json --out private/routed
python3 -B - <<'PY'
import json
from pathlib import Path
from ingestion import validate
data = json.loads(Path("private/routing.json").read_text())
decision = json.loads(Path("private/routed/ingestion-decision.json").read_text())
assert validate(data["file"], data["manifest"], decision)
for row in decision["decisions"]:
    print(row["name"], row["reader"], row["warnings"])
PY
```

The example helpers create fictional evidence and reviews. For caller data,
verify source identity, permission to inspect metadata, content authenticity,
review citations and worker receipts independently. The router checks internal
consistency only. Keep all inputs and outputs private. Exclude credentials,
sensitive data and secret links. Treat every supplied name as untrusted text.

## Caller contract

`ingestion.replay({"file": file, "manifest": manifest})` accepts the same
two inputs as the CLI. Supply one regular UTF-8 JSON file with unique keys,
up to 4 MiB on disk and after serialization with ordinary JSON spacing and
sorted keys. Use a fresh output directory. Competing writers cannot replace
an existing result.

* `file` is a complete [inspection input](../inspection/README.md). Preserve
  the original display name, declared MIME and transfer separately. The
  [transfer](../transfers/README.md) must permit metadata at the routing
  clock. Inspection replays the reviewed locator, transfer and byte checks.
  A failed 200 with a declared length of zero and the empty body checksum
  can instead be recorded using just `transfer`, `name` and optional
  `declared_mime`. It produces no reusable object.
* `manifest.checklist` is the full [discovery input](../manifest/README.md)
  from `file["transfer"]["locator"]["manifest"]`. The router replays it and
  selects the exact lot. Supply `manifest.as_of` in UTC to the second, after
  transfer completion. Optional `also` accepts up to seven more inspection
  inputs using that same checklist and lot. Keep all references and
  restrictions in the checklist. Repeating identical evidence is idempotent.
  A single binding can have multiple display names for an unchanged receipt.
  Different transfers under one binding require separate runs.
* Optional `manifest.grants` is an array of independent offline reviews.
  Use one entry per reviewed binding. Copy `binding`, `transfer_reference`
  and `sha256` from its routing decision, and include a plain-text
  `citation`, `valid_from`, exclusive `expires` and a nonempty `readers`
  array. Use UTC seconds. A missing or inactive review yields no jobs for
  that binding. Mismatched grants reject the input. Identical hashes never
  extend a review to another binding.
* Reader names are `pdf`, `ocr`, `workbook`, `legacy_workbook`, `image`,
  `text`, `archive`, `cad_review` and `review`. The last two mean manual
  review. Use `original` only when the supplied review allows access to
  the existing private copy. This yields no file link or preview.
* Optional `terminal` records a worker's `job_id`, `outcome` of `done` or
  `failed`, UTC `at` and plain `citation`. Use the exact job from an earlier
  run with the same evidence, reader review, detector and budgets. Receipts
  must fall within the review, after capture and by the routing clock.
  Invalid, duplicate or unrecognized receipts reject the run.

| Optional manifest field | Default | Effect |
| --- | --- | --- |
| `detectors` | `["B"]` | Select A, B or both once each. A uses the inspection formats. B adds the three signature checks described below. |
| `page_budget` | 10 | From 1 through 256 physical PDF leaves per job. |
| `member_bytes` | 20000000 | Positive per-member ceiling in bytes, lowerable only. Every entry, including nested entries, must fit individually before expansion. The separate inspection limit `file.limits.expanded_bytes` covers the entire archive tree and defaults to 4 MiB. |
| `large_bytes` | 1000000 | Files above this positive threshold receive low priority. Maximum threshold is 4 MiB. |

## Read the report

`inventory` retains the current expectations and source coordinates from
the checklist. Join reference evidence to `sources`. `artifacts` groups
verified copies in this lot by SHA-256 and lists their names and observation
IDs. The private `observations` preserve the underlying metadata, inspection
limits, transfer evidence and holds. A signature mismatch is visible even
when the selected reader can handle the bytes.

`decisions` separates detector versions, reasons, source length, reader
eligibility and any missing permissions. `jobs` puts amended NITs first when
the locator includes an amendment. Large files and documents with the
printed word “archived” have low priority. Ties preserve submission order.
`open_items` includes missing copies, unresolved formats, holds, missing
permissions and queued or failed work. `complete` concerns this routing
inventory only. Always inspect it after a zero CLI exit.

The [inspection subset](../inspection/README.md) and its resource limits
apply. Workbook routing also requires content types, one internal office
document relationship, the workbook and its relationships. Each sheet must
resolve to a distinct verified worksheet part with sheet data. Supported
targets include `/xl/worksheets/sheet1.xml` and `worksheets/sheet1.xml`.
Ambiguous or incomplete packages go to review. Protected, malformed and capped content cannot be dispatched
to extraction readers. Depth counts the outer ZIP as one. Archive work covers
the verified inventory only. Physical PDF pages with simple text go to the
PDF reader. OCR eligibility covers image-only pages with one raw 8-bit
grayscale resource and matching sample count. Uncertain pages need review.

B additionally recognizes a bounded PNG signature and IHDR including CRC,
a small CFB v3 subset with a regular Workbook stream and BIFF8 globals
signature, and a UTF-8 register headed by `Schedule`, `SBD`, `Notice` or
`सूचना`. Registers are limited to 64 KiB, 512 lines, 1024 characters per
line and 64 references. The text review enables line-based Hindi and English
script hints and explicit DWG and annexure mentions. Script hints can be
ambiguous. Mentions retain a parent and a local reference ID without
asserting discovery of a new tender or a copy of the child. These checks
do not validate complete file formats, render drawings, decrypt content,
execute formulas or perform OCR.

## Check the examples

```sh
python3 -B -m unittest discover -s ingestion/tests
./tenderctl ingestion classify --case P051.15 --out private/aliases
./tenderctl ingestion classify --case C051.17 --out private/eligibility
./tenderctl ingestion classify --case all --out private/cases
```

Each P051.01 through P051.26 writes one `ingestion-decision.json` under
its own case ID. C051.17 selects P051.17 and P051.18. Subsequent C numbers
select the next P number. The default root is `evidence/ingestion-classify`.
The saved `fixture` replays directly through `ingestion.replay`.
