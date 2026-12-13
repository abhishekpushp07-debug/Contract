# Inspect an offline drawing package

Use `drawings.inspect_members(archive)` to inventory a saved ZIP and optionally
verify individual entries. Keep the original and the report private. The reader
replays the supplied [transfer](../transfers/README.md) and its scope, policy,
grant, clocks and checksum. The caller must authenticate the evidence, publisher
and tenant and establish the right to inspect the material. No network request,
password attempt, external refresh, ZIP extraction to disk or publication occurs.

## Try a package

Run from the repository root on Linux with Python 3.11+, SQLite and a trusted
local filesystem supporting hard links. Choose new destinations.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from inspection.fixtures import archive, panel, pdf, workbook

body = archive([("north/plan.pdf", pdf()), ("south/plan.pdf", pdf(2)),
                ("prices/bill.xlsx", workbook(("East",)))])
saved = panel(body, "plans.zip", verify=[2, 3])
with Path("private/plans.json").open("x", encoding="utf-8") as f:
    json.dump(saved, f, sort_keys=True)
PY
./tenderctl drawings inspect-members --input private/plans.json --out private/manifest
python3 -B - <<'PY'
import json
from pathlib import Path
from drawings import validate

saved = json.loads(Path("private/plans.json").read_text())
report = json.loads(Path("private/manifest/drawings-decision.json").read_text())
assert validate(saved, report)
north, south, bill = report["members"]
assert north["state"] == "inventory_only" and "sha256" not in north
assert south["verified"] and south["pages"] == 2
assert bill["workbook"]["sheets"] == ["East"]
print(report["inventory"])
PY
```

The example helpers make fictional transfer evidence and file bytes. For caller
data, supply a unique-key UTF-8 JSON object up to 4 MiB on disk and after
sorted-key serialization. The CLI takes a regular file. Each run creates a
new private decision and rejects replacement of existing files.

* `transfer` is a complete C044 input with a final verified representation and
  visible metadata grant. `name` is the display name. For a final 206 also give
  `body_b64`, the whole file in padded standard base64. Original length and
  digest must match the final receipt.
* Omit `verify` for directory inspection only. To inspect selected files use a
  list of distinct one-based central directory ordinals. A selected ZIP's
  directory is inventoried and selected workbooks include their parts.
  Use `"all"` to inspect eligible entries recursively.
* Optional `limits` accepts positive integers up to the defaults below.
  `resume` accepts a saved checkpoint object.

## Interpret a decision

Read `state`, `warnings` and each member even after a zero exit. A report of
`available` covers the listed files only. It establishes neither the completeness
of the publisher's packet nor permission to download anything. An unreadable
directory, including a RAR without a decoder, has null members and inventory.
Preserve the original at the returned transfer reference. The reader never
saves a copy for the caller.

`members` follows central directory order. Each row keeps the exact decoded path,
local header and data offsets, ordinal, compressed size, advertised size, CRC,
parent digest and parent reference. Keep the member reference when joining
observations. Identical names and identical bytes can belong to different
entries, lots or archives. Treat all names and labels as untrusted text. Never
use them directly as filesystem paths, commands or markup.

| Field | Interpretation |
| --- | --- |
| `state=inventory_only` | Name and directory metadata alone. No payload digest or verified contents. |
| `verified=true` | This member's output length and CRC checked and its SHA-256 was computed. Format parsing can still fail or report a gate. |
| `inventory.verified_workbooks` | Byte-verified members with complete bounded part reads, passive C046 metadata and local sheet targets in the supported OOXML subset. |
| `state=gated` | An encrypted member or protected document. Its visible name remains in the inventory. |
| `state=upstream_integrity_failure` | Inconsistent member bytes in the supplied archive, even if its whole-file checksum matched. |

Totals describe one directory at a time. Inspect `archive` on a nested member.
The job-wide `used` counters include inner entries and workbook parts. Blocked,
skipped, deferred, unsupported and malformed observations preserve a reason.
Duplicate or normalized-colliding names remain separate and receive a warning.

## Bounds and supported formats

The job uses the [C046](../inspection/README.md) classic ZIP directory parser,
small-member eligibility and CRC reader, PDF metadata and passive workbook
reader. Selective inspection performs directory checks before any expansion.
Every attempted expansion reserves its full advertised length and failed reads
stay charged. The inflater cannot exceed that reservation. Members above
4 MiB use a bounded DEFLATE digest pass in chunks of up to 64 KiB, with
`hash_only` and no format interpretation. Total workbook part size is capped
at 4 MiB per workbook.

| Limit | Default |
| --- | ---: |
| `expanded_bytes` across all levels | 20000000 |
| `ratio` per member | 100 |
| `members` including nested entries and workbook parts | 100 |
| `depth` counting the outer archive as one | 2 |
| `pages` across PDFs | 256 |
| `canvas` square points per PDF page | 16000000 |
| `pixels` per planned raster preview | 4000000 |

* ZIP support inherits C046 restrictions, including no ZIP64 or multi-disk
  archives. Unsafe paths and special filesystem entries stay unopened.
* OOXML support accepts canonical internal paths such as `worksheets/sheet1.xml`
  relative to the workbook or `/xl/worksheets/sheet1.xml` from the package root.
  Targets with escapes, dot segments, query strings or fragments are held.
  No macros, formulas or external links run. A successful
  metadata read does not certify workbook correctness or safety.
* Drawing metadata supports a small ASCII DXF ENTITIES section with LINE
  and TEXT records, up to 256 KiB and 8192 lines. Group 1 labels may include
  `DRAWING SK/01-A`, `REVISION A`, `REVISION B SUPERSEDES A`, `SHEET S1`
  and `PREVIEW plan.png`. The reader records source lines and accepts a
  single explicit revision chain. It does not infer history from filenames.
* A bounded ASCII index starts with `DRAWING INDEX` and has up to 64 lines
  such as `BOQ ITEM 7 CITES D-12` or `EXTERNAL D3.dwg`. Matches use exact
  observed sibling titles or paths. Ambiguous and absent references stay
  unresolved. No cited file is fetched.
* DWG detection uses a signature. A PNG preview records header dimensions
  and plans a bounded target rectangle without decoding pixels. Vector and
  supplied preview retain separate references. No CAD or raster renderer
  runs. Keep independent safety review and process isolation in place.

## Restart and replay

```python
from drawings import inspect_members, save_checkpoint
from pathlib import Path
import json

saved = json.loads(Path("private/plans.json").read_text())
path = Path("private/first-two.json")
save_checkpoint(saved, 2, path)
# A fresh process can load both files after the first one stops.
restored = dict(saved, resume=json.loads(path.read_text()))
decision = inspect_members(restored)
assert decision["resumed"] == 2 and len(decision["members"]) == 3
```

A checkpoint stops after a proper prefix and syncs the private file and
directory. Resume revalidates the saved prefix against the same input, including
member coordinates, content checks and budget use. It then extends the prefix
once and resolves sibling links. Recovery protects record identity and totals.
It rereads the prefix and provides no speedup.

```sh
python3 -B -m unittest discover -s drawings/tests
./tenderctl drawings inspect-members --case C059.02 --out private/paths
./tenderctl drawings inspect-members --case all --out private/examples
```

The 26 examples each produce one `P059.nn/drawings-decision.json`. C059.02
selects P059.02 and P059.03. Later pocket numbers select the following case.
Reload a saved JSON record and run `inspect_members(record["fixture"])` to
reproduce `record["decision"]`. Each example rejects a targeted alteration.
The tests include two synthetic editions with 30 and 72 entries. Their
illustrative allocation of eight and five checked workbooks leaves 89
inventory-only members. These counts demonstrate reconciliation on generated
bytes and make no claim about a live publisher.
