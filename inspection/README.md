# Inspect an offline document

Use `inspection.inspect_document(panel)` to inventory the final verified bytes of a
[transfer](../transfers/README.md). Keep the result private. A successful replay
checks consistency with the submitted evidence. The caller remains responsible
for authenticating the publisher, review, tenant, file and inspection rights.
Only supply authorized, non-sensitive offline material. No network access,
execution of supplied content, extraction to disk, publication or download
rights are provided.

## Reproduce a mixed archive

Run from the repository root on Linux with Python 3.11+, SQLite and a trusted
local filesystem supporting hard links. Choose a new private output directory.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from inspection.fixtures import archive, panel, pdf

body = archive([
    ("east/deck.dwg", b"AC1024" + bytes(64)),
    ("west/deck.dwg", b"AC1032" + bytes(64)),
    ("amendment.pdf", pdf(encrypted=True)),
], compress=True)
saved = panel(body, "drawings.zip", limits={"members": 8})
with Path("private/drawings.json").open("x", encoding="utf-8") as f:
    json.dump(saved, f, sort_keys=True)
PY
./tenderctl inspect document --input private/drawings.json --out private/first-reading
python3 -B - <<'PY'
import json
from pathlib import Path
from inspection import validate

saved = json.loads(Path("private/drawings.json").read_text())
report = json.loads(Path("private/first-reading/inspection-report.json").read_text())
assert validate(saved, report)
east, west, locked = report["file"]["members"]
assert east["path"] == "east/deck.dwg" and west["path"] == "west/deck.dwg"
assert east["sha256"] != west["sha256"]
assert locked["state"] == "encrypted" and locked["preview"] == "held"
print(report["failures"])
PY
```

The example helper creates synthetic transfer evidence. The protected PDF is
a blank page with a standard security dictionary. The drawing samples contain
only version signatures and inert bytes. The reader checks the signatures and
reports `no_cad_renderer`. It never tries to open the PDF with a password.

## Caller data and decisions

Supply a unique-key UTF-8 JSON object up to 4 MiB on disk and after sorted-key
serialization. The CLI reads a regular file and writes one new
`inspection-report.json`. Competing writers cannot replace an existing report.

* `transfer` is the complete C044 **input** with a verified final attempt and a
  visible metadata manifest. The replay uses C044's temporary staging, scope,
  grant and evidence checks. A final 200 supplies all bytes. For a final 206,
  also give `body_b64`, the complete original in padded standard base64. When
  provided it must match the final manifest length and hash. Preserve the
  original privately. The report contains its digest and reference.
* `name` is the original display filename. Optional `declared_mime` records the
  supplied type without parameters, defaulting to the final transfer MIME.
  Optional `member_mimes` maps one-based top-level ZIP ordinals encoded as
  decimal strings to declared MIME types. These labels can produce mismatch
  warnings. They never choose the reader. The C044 envelope restrictions
  still apply, so the HTML mismatch example uses a declared PDF member in an
  independently verified ZIP.
* Optional `limits` accepts positive integers up to the defaults below. Use
  smaller bounds for restricted jobs. The first four quantities in the table
  describe the entire inspection tree. Reserved capacity remains charged
  even if subsequent integrity checks fail.

| Key | Default | Meaning |
| --- | ---: | --- |
| `members` | 100 | Directory entries across archives and workbooks. An over-limit directory is rejected before enumeration. |
| `expanded_bytes` | 4194304 | Total reserved uncompressed member bytes, including nested container bytes. |
| `depth` | 2 | Outer ZIP counts as one. A deeper ZIP can be identified but its directory stays closed. |
| `pages` | 256 | PDF page objects visited. |
| `canvas` | 16000000 | Maximum page area in square points after applying the PDF user unit. |
| `preview_bytes` | 4096 | Per-PDF metadata preview buffer. |

Inspect `file.state`, `file.preview`, warnings and each member. A zero CLI
exit can include holds. A partial archive preserves successful siblings.
`failures` records reasons with the chain of one-based member ordinals.
Member `decision` concerns eligibility for an in-memory read only. Use the
events and state for the outcome. Retain exact paths and ordinals together.
Treat all names and metadata as untrusted text. Never use them as filesystem
paths, markup, spreadsheet instructions or commands. Use
`validate(panel, decision)` to replay and compare all fields.

## Supported subset

* Classic single-revision PDFs with one cross-reference table, generation-zero
  dictionary objects, direct lengths, integer media boxes and a page tree of
  depth under 16. The reader checks object offsets, page counts and dimensions.
  Text-layer hints cover simple uncompressed single-stream text operations and
  image-only pages. More complex content can yield `unknown`. The optional
  preview is a bounded plain-text page inventory. Buffer exhaustion drops the
  preview and preserves the observation. There is no renderer, OCR, decryption
  or active content interpreter.
* Single-disk classic ZIP with contiguous local records, stored or deflated
  members and bounded UTF-8 or CP437 names. The reader checks local headers,
  offsets, optional signed data descriptors, output sizes and CRCs. It rejects
  unsafe paths and special entries. NFKC and case folding identify collisions
  without combining the originals. ZIP64, archive comments, other compressors
  and password-based extraction are outside this reader.
* OOXML with `xl/workbook.xml` and standard spreadsheet namespaces. Sheet
  names, worksheet formula counts, macro part names and external connection
  indicators come from the supplied parts. The macro fixture has a
  macro-enabled content type with a non-executable placeholder. The reader
  uses bounded UTF-8 XML, rejects declarations such as DTDs, and follows no
  relationship. XML parts scanned for metadata are limited to 512 KiB,
  16,384 elements and 1,024 characters per tag segment. No calculation,
  macro execution or refresh takes place. Part indicators cannot certify
  the absence of active content.

This is a bounded metadata reader. It does not certify safety, validate every
format feature or provide a process sandbox. Keep independent retention,
malware review and resource isolation in place.

## Check the examples

```sh
python3 -B -m unittest discover -s inspection/tests
./tenderctl inspect document --case P046.17 --out private/depth
./tenderctl inspect document --case C046.10 --out private/inert
./tenderctl inspect document --case all --out private/replay
```

The default output root is `evidence/inspect-document`. Each P046.01 through
P046.26 writes one decision in its own folder. C046.10 runs both P046.10 and
P046.11. Later pocket numbers select the following P number. Each case checks
independent expected facts, rejects its targeted mutation and replays its
serialized input.
