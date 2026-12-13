# Review Hindi and English scans offline

Use `ocr.recognise(page_image, locale)` to build a private transcript with
word and region locators. The bundled reader matches a small fixed test
alphabet against actual grayscale samples. You can also supply observations
from a separate offline reader for other fonts and layouts. Each reading
keeps its revision, source crop and uncertainty. All deadlines require
human verification. This worker never sends alerts, changes the original,
calls an OCR service, starts another program or publishes a transcript.

This checks consistency of supplied evidence. Independently authenticate
the publisher, file, tenant, clock, permissions, review authority and any
caller readings. Only process approved, non-sensitive copies. Protect the
inputs, transcripts and originals under the applicable retention policy.

## Cover one closing digit

Run from the repository root on Linux with Python 3.11+, SQLite and a
trusted private filesystem supporting hard links. Choose a new output.
The example creates a real single-image PDF with fictional routing and
review evidence. The layouts describe positions and roles. No target
transcript is passed to the matcher.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
import json
from pathlib import Path
from ocr import recognise
from ocr.fixtures import request, scan

spec = scan(["अंतिम दिनांक ३०/११/२०२६"], kinds=["deadline"], obscure=(0, 2, 1))
saved = request([spec], revisions=["V1", "V2"])
trace = recognise(saved["page_image"], saved["locale"])
assert trace["review_required"] and trace["alerts"] == []
field = trace["pages"][0]["regions"][0]
assert field["raw"] == "अंतिम दिनांक ३�/११/२०२६"
assert "uncertain_glyph" in field["warnings"]
with Path("private/scan.json").open("x", encoding="utf-8") as output:
    json.dump(saved, output, sort_keys=True)
PY
./tenderctl ocr recognise --input private/scan.json --out private/transcript
python3 -B - <<'PY'
from hashlib import sha256
import json
from pathlib import Path
from ocr import reopen, validate

data = json.loads(Path("private/scan.json").read_bytes())
result = json.loads(Path("private/transcript/ocr-decision.json").read_bytes())
assert validate(data, result)
word = result["pages"][0]["regions"][0]["words"][2]
pixels = reopen(data, word["locator"])
assert sha256(pixels).hexdigest() == word["locator"]["crop_sha256"]
print(word["normalized"], word["locator"]["box"])
PY
```

Omit `obscure` for the control. Its date reads `३०/११/२०२६`. Coordinates
to `obscure` are zero-based line, word and cell. For more examples see
[fixtures.py](fixtures.py) and the [test alphabet](glyphs.py).

## Caller data

The CLI and `ocr.replay(data)` take an object with `locale` and `page_image`.
Use unique UTF-8 JSON keys and at most 4 MiB on disk and in sorted-key
encoding. The CLI reads one regular file and atomically creates a new
`ocr-decision.json`. A successful exit means a report was saved. Inspect
each page and its warnings before using any reading.

* Use `hi-IN`, `hi`, `en-IN` or `en`. The script probe uses visible glyphs.
  A region containing only common symbols falls back to the locale.
* Supply `page_image.source` and `page_image.hash` as for
  [the PDF reader](../pdftext/README.md). It replays the
  [inspection](../inspection/README.md), routing and review checks. The
  caller needs a current grant covering PDF and OCR, plus queued OCR
  work for each selected scan. The parser accepts one uncropped image
  placement per selected page, inside the visible PDF crop, in the
  supported upright, uncompressed 8-bit DeviceGray subset. Mixed layers,
  page rotation metadata, clipped images and overlaid PDF rules are
  unsupported. Rotation of the actual samples is handled separately.
  The reader's indexed object supplies bytes only after matching the
  physical page, placement, image dimensions and SHA-256.
* Set `page_image.pages` to 1–16 entries in increasing physical order.
  Each has one-based `page` and a list of up to 32 `regions` in reading
  order. A region contains `kind` and up to 32 `words`. Supported kinds
  are `paragraph`, `heading`, `table`, `deadline` and `amount`. Supply
  non-overlapping `box` coordinates on each word. These are integer
  [left, top, right, bottom] pixels from the top left, exclusive of the
  right and bottom. Use corrected coordinates for the reference grid
  and original coordinates for caller readings.
* Optional page `marks` holds up to 16 visible, manually identified
  `stamp` or `handwriting` annotations, each with `kind` and a source
  `box`. The worker checks ink and overlap. It cannot classify arbitrary
  handwriting, recognise signatures or reliably detect unannotated stamps.
* Optional page `truth` supplies up to 1024 reference characters for
  unit-cost Levenshtein distance divided by reference length. Compare
  Unicode code points, including inferred single spaces between words and
  newlines between regions. Optional region `label` and `reference` enable
  exact field comparison. Each labelled region counts once. Neither
  reference is used for recognition.
* Optional word `correction` records an opaque `reviewer` identifier,
  printable `citation`, full `locator`, `revision`, exact `prior` reading
  and different `corrected` text. This is an annotation on a unique
  observation. Reopen the original to verify it independently.

### Reference grid

`page_image.revisions` defaults to `["V1"]`. Use `["V2"]` or
`["V1","V2"]` for a second binary threshold or comparison. The model
uses 14 by 16 pixel cells, one supported glyph or Hindi syllable per
cell. Every word box is one cell high and a whole number of cells wide.
Provide the intended grid even when some ink is missing. The matcher
searches 0 and 180 degrees and integer skews from −2 to 2 degrees. It
uses a vertical shear to rectify small baseline slopes. The inverse maps
corrected pixel centres to original pixels. First add
`round(x * slope)` to y, then multiply each coordinate by its axis sign
and add its offset. A reported baseline is the lowest dark row in a word.
`locator.box` is the enclosing original pixel rectangle. `locator.pdf_box`
gives [left, bottom, right, top] in PDF points. `reopen(data, locator)`
verifies the entire word or region reference by replay before returning
the original crop as row-major grayscale bytes.

The matcher excludes nearly solid edge strips and measures contrast.
A script probe narrows the alphabet for each region. V1 treats samples
below 112 as dark and V2 uses 160. Agreement on clear pixels takes
priority over the threshold match. Samples from 25 through 230 are
uncertain. A match with uncertain pixels or mismatches stays unresolved.
Scores measure grayscale similarity over combined ink and have no
statistical calibration. At most eight alternatives are retained for a
partially obscured glyph. A replacement character in the consensus
marks an unresolved cell. Individual readings remain available. A clean
pixel substitution may resemble another valid glyph. Check critical
values against the legal original even when scores are high.

### Other offline readers

Use `page_image.revisions = ["caller"]` with previously obtained, authorised
observations. Each word has an original `box` and one or two `readings`.
Prepare its reference with `ocr.locate(page_image, page, box)` after
selecting the page. Each observation needs that complete `locator`,
an opaque `model` and `revision`, a printable `citation`, the observed
`raw` string (empty for no response) and integer `score_bp` from 0 to
10000. Use at most 256 printable characters for observations, corrections,
field references and citations. Distinct readers can disagree. The
worker checks the binding, records the observations as caller supplied
and always flags them for review. It cannot authenticate a claimed engine
run or independently establish its accuracy.

## Interpreting the trace

The reference grid has no general layout detector or language model.
The operator supplies word segmentation, field roles, mark classifications
and reading order. A paragraph has its own region locator for private
inspection. `normalized` maps Devanagari digits to ASCII and preserves
other text. The lookup recognises the two literal deposit terms
`धरोहर राशि` and `EMD` with code-point spans. The limited amount parser
checks whole rupees, up to 16 digits, Indian grouping and a possible
missing comma. Regrouping always requests review. OCR dates never imply
a time zone, legal deadline or notification entitlement.

Check `review_required`, page and region `status`, `warnings` and
`retry_jobs`. An empty response can occur on a nonblank scan. A contrast
or empty-output retry is proposed once per affected page for separately
authorised follow-up. Jobs are local data only. Other flagged content,
including disputed readings, needs manual review. A partial page
selection says nothing about unselected pages.

The 40 million pixel header limit returns an oversized hold without
decoding that scan. Existing delivery and PDF limits are tighter for
valid uncompressed input. The worker additionally enforces a 4096 pixel
side limit, one million selected pixels per request and 128 words and
512 grid cells per page. Keep compute and storage independently isolated.

## Verify the offline examples

```sh
python3 -B -m unittest discover -s ocr/tests -v
./tenderctl ocr recognise --case P053.18 --out private/time
./tenderctl ocr recognise --case C053.06 --out private/languages
./tenderctl ocr recognise --case all --out private/examples
```

The default output root is `evidence/ocr-recognise`. Every P053.01 through
P053.26 gets its own directory and one JSON trace. C053.06 selects P053.06
and P053.07. Later C numbers select the following P number. Every case
checks independent facts, rejects its particular error and replays the
serialized fixture through `ocr.replay`.
