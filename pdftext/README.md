# Reopen a private PDF quotation

Use Python 3.11+ on Linux with SQLite and a trusted local filesystem that
supports hard links. This offline reader checks the consistency of caller
evidence. The operator must independently authenticate the publisher, bytes,
tenant, review authority, permission to extract and retain text, and clock.
Keep evidence and results private. Exclude sensitive material. This module
makes no network requests and issues no download, distribution or alert rights.

## Example with an offset crop and clockwise rotation

Run from the repository root. The example helpers generate real PDF bytes
and fictional transfer and review evidence. Choose a new output directory.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from pdftext import bind, extract_page
from pdftext.fixtures import request

pages = [dict(runs=[(60, 550, title)]) for title in
         ("Invitation", "Contents", "Definitions", "Scope")]
pages.append(dict(
    rotation=90, crop=[24, 24, 588, 768], label="iii",
    runs=[dict(x=160, y=90, turn=90, text="Refund the deposit "),
          dict(x=160, y=204, turn=90, text="on completion."),
          dict(x=560, y=370, turn=90, text="iii")]))
saved = request(pages, page=5, quote=dict(page=5, text="deposit on completion"))
with bind(saved["source"]):
    page = extract_page(saved["hash"], 5)
    assert page["printed_label"] == "iii" and page["rotation"] == 90
with Path("private/terms.json").open("x", encoding="utf-8") as f:
    json.dump(saved, f, sort_keys=True)
PY
./tenderctl pdftext extract-page --input private/terms.json --out private/reading
python3 -B - <<'PY'
import json
from pathlib import Path
from pdftext import Reader, validate

saved = json.loads(Path("private/terms.json").read_bytes())
report = json.loads(Path("private/reading/pdftext-decision.json").read_bytes())
assert validate(saved, report)
reader = Reader(saved["source"])
locator = reader.reopen(report["locator"])
assert locator["page"] == 5
first, second = locator["rectangles"]
assert first["box"] == [152, 156, 162, 204]
assert second["upright"] == [180, 128, 258, 138]
print(locator["printed_label"], first["text"], second["text"])
PY
```

For other synthetic documents, `pdftext.fixtures.pdf(pages)` returns bytes
and `source(body, name="Terms.pdf", page_budget=5)` wraps those bytes. Each
page can supply `runs` as triples of baseline x, baseline y and text or
dictionaries as above. Use optional `size` and `hidden`. For a grayscale scan,
use `image=(x, y, width, height, pixel_width, pixel_height, samples)` with
8-bit row-major bytes. Use `lines=[(x1, y1, x2, y2)]` for thin rules.
Page dimensions default to 612 by 792 points. An empty dictionary creates
a blank page. A `label` sets PDF page-label metadata. Supply a matching text
run in the margin to print the label too.

## Caller contract

`pdftext.replay(data)` and the CLI accept the same unique-key JSON object.
Use a regular UTF-8 file up to 4 MiB on disk and in sorted-key JSON. The CLI
writes one private JSON report without replacing existing files.

* Set `source` to one complete [routing input](../ingestion/README.md) with
  one inspected file, one detector and the matching checklist and grant.
  The router replays the [inspection](../inspection/README.md) and transfer
  checks. Only a current PDF grant and a full set of authorized jobs for the
  object's pages can start a session. PDF and scan jobs must be queued.
  For uncertain pages, including blank pages and unfamiliar operators,
  supply a separate review permission and a completed manual review receipt
  for each review job in `manifest.terminal`. Only do this after real review
  has confirmed the proposed use. Protected content and unresolved checks
  are ineligible. The reader never runs OCR.
* Give the verified 64-character SHA-256 hex digest as `hash`. Optional
  `page` selects one physical leaf, starting at 1. Omit it for all leaves.
  Use `Reader(source).extract_page(hash, page)` for direct access, or
  `extract_page(hash, page)` within `bind(source)`. Neither reads a file by
  path or digest. The caller must supply and independently retain the original.
* Optional `quote` takes a physical `page`, printable `text` of at most 512
  characters, and optional one-based `occurrence`. The Python equivalent is
  `reader.quote(hash, page, text, occurrence=1)`. A new reader can
  `reopen(locator)` against the same saved evidence. It reconstructs and
  checks all fields. To check an entire report use `validate(data, report)`.
* Optional `version` selects A or B. B is the default and joins alphabetic
  line-end hyphen wraps before lowercase continuations. A retains the hyphen.
  With B, `compare=true` keeps the A output and reports differing run text.
  Optional `sample` takes an integer `seed` from 0 through 4294967295 and a
  `count` of up to 16 selected pages. Sampling requires a searchable run on
  each sampled page. It uses a local seeded pseudorandom generator.
* For a whole document, optional `interrupt_after` stops after a positive
  number of committed leaves below the page count. This exercise closes a
  private temporary SQLite journal, rebuilds the session and resumes from
  its committed prefix. The journal is removed after the report is built.

For persistence, pass a dedicated single-writer SQLite connection to
`reader.resume(db, after_commit=callback)`. The callback receives the
physical page number and a digest pin after each transaction. Store the
latest pin privately and independently of that database. To restart, open
the same protected database and use `Reader(source).resume(db, pin)` with
the identical version and scope. This verifies the ordered prefix before
appending missing leaves. It rejects stale pins, gaps and modified records.
An interruption between a commit and safe storage of its pin requires a
fresh rebuild. Pins check consistency only. Protect the database, backups
and pin store and enforce access expiry and deletion independently.

## Reading and interpreting the evidence

The physical sequence comes from the checked page tree. `label` is the
catalog's page label. `printed_label` is recorded only if a visible marginal
run matches it. Neither renumbers a page. Original `box` values are
[left, bottom, right, top] in PDF points. Displayed `upright` values are
[left, top, right, bottom] relative to the rotated crop's top left. Heights
use an approximate text cell from 0.2 em below to 0.8 em above the baseline.
These are selection rectangles. Rendering, ink bounds and author intent
require visual review.

Each run retains its original decoded text, hex glyph bytes, font, stream
object, zero-based token byte range and role. Unmapped-glyph warnings
point at the first byte of the encoded glyph in the uncompressed stream.
A run's optional `unmapped` list records zero-based glyph positions,
independently of its visibility and role. For an uncertain body run,
`verbatim` retains decoded characters and replacement marks, while search
uses one replacement mark to prevent matches within or across the run.
Uncertain sideways runs cannot supply quotations. Character ranges on
quotations and search offsets are zero-based with exclusive ends.
`verbatim` retains body text with inferred separators. `search` folds case
and whitespace while preserving paragraph breaks. Consult the original runs
to distinguish inferred separators from printed spaces. Invisible, clipped
and repeated marginal runs stay outside the body. A visible sideways run
can be located individually after ordinary search matches. Its search range
is local to that run. The reader infers no paragraph order for such runs.

A successful command can include failed or partial pages. Check every
`status`, `warnings` and `images` entry before use. Image regions give
placement, dimensions and sample digest for separate authorized OCR review.
Mixed pages retain both layers. Document `complete` requires every physical
page and only complete or blank statuses. It is a parsing observation.
Semantic accuracy, missing content, visual occlusion and altered text layers
can require manual review.

## Bounds and checks

The inspection limits apply, including 256 physical leaves and a bounded
canvas. Tasks respect the router's page budget. Detecting repeated margins
can require a separate bounded pass across all authorized pages, including
during a single-page lookup. Repeated headings, page fractions, two-column
gutters and paragraph gaps use layout heuristics.

The parser accepts classic generation-zero dictionary objects, integer boxes
and right-angle rotations, a flat page-label number tree and at most one
uncompressed stream of 64 KiB per leaf. It supports simple literal and hex
strings, single-byte Courier, a printable ASCII subset of Helvetica, and
unit-advance Type 3 fonts with a small explicit ToUnicode bfchar map.
Supported operations cover integer text placement, Tj, ordinary and invisible
render modes, straight rules and raw grayscale images. Each page allows 128
text runs, 4096 glyphs, 128 rules, eight image placements and 64 detailed
warnings. Unsupported page content fails closed. It does not interpret
scripts, font programs, compressed objects, complex text shaping, arbitrary
graphics or interactive layers. Run the reader in independently restricted
storage and compute resources.

```sh
python3 -B -m unittest discover -s pdftext/tests -v
./tenderctl pdftext extract-page --case P052.22 --out private/restart
./tenderctl pdftext extract-page --case C052.02 --out private/labels
./tenderctl pdftext extract-page --case all --out private/cases
```

The default directory is `evidence/pdftext-extract-page`. Each case writes
one `pdftext-decision.json` inside its P directory. C052.02 selects P052.02
and P052.03. Later C numbers select the next P number. The saved `fixture`
replays through `pdftext.replay`.
