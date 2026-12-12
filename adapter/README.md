# Parse a saved tender page

Use Python 3.11+ and approved offline material. The adapter returns a private
report with the observed rows, original cells, warnings and navigation hints.
It makes no requests and never infers withdrawals. Collection rights, source
verification, retention and publication each need separate review.

## Run a local example

From the repository root, create a synthetic capture with an official directory
citation on a reserved domain. The example computes the stable tenant key from
the same [identity panel](../sources/onboarding.md) used for onboarding.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from base64 import b64encode
import json
from pathlib import Path
from sources.onboarding import evaluate

url = "https://board.example/works/register"
tenant = dict(buyer="water", source_id="board", tenant="east", selector="east-works")
citation = dict(kind="official", source="Water directory p. 3", observed_at="2026-04-01T07:00:00Z")
identity = dict(candidates=[dict(tenant, url=url, display_name="Water works")],
                links=[dict(tenant, url=url, evidence=citation)])
key = evaluate(identity)["profiles"][0]["source_key"]
body = """<table>
<tr><th>Tender ID</th><th>Title</th><th>Amount</th><th>Canal</th></tr>
<tr><td>002</td><td>Gate repair</td><td>Pending</td><td>North</td></tr>
</table>""".encode()
capture = dict(source_key=key, url=url, mime="text/html", body_b64=b64encode(body).decode(),
               observed_at="2026-04-02T11:00:00Z", fetched_at="2026-04-02T11:00:02Z",
               processed_at="2026-04-02T11:00:04Z")
panel = dict(identity=identity, request=dict(tenant, operation="listing"), capture=capture)
with Path("private/page.json").open("x", encoding="utf-8") as output:
    json.dump(panel, output)
PY
./tenderctl adapter replay --input private/page.json --out private/page-run
```

Read `private/page-run/adapter-contract.json` after a zero exit. The row keeps
`002`. The amount stays null with an `invalid_amount` warning. The unknown
`Canal` column retains `North` and the fourth column coordinate. A completed
report may also contain a rejection. Inspect `status` before using the rows.
Use a fresh destination for each input run. Private reports require a local
filesystem supporting hard links. If two writers compete for the same name,
one succeeds and the other leaves the published decision intact.

For your own page, supply the original bytes in padded standard base64 and
optionally pin `capture.sha256` as lowercase hex. Use a regular UTF-8 JSON
file up to 2 MiB. The CLI rejects duplicate members. Keep credentials, personal data,
signed links and restricted material out of the input. The report omits the
body but includes original text and links. Store both privately.

* Supply the full buyer, source, tenant and selector on every request. The
  capture's source key and static HTTPS URL must match a profile backed by
  an exact official citation. Supply a citation for the actual page URL.
  The caller verifies the citation, tenant selection and capture independently.
  For `detail`, also give `request.official_id` exactly as printed.
* Observation, acquisition and processing clocks use UTC to the second.
  Processing must be at or after both earlier clocks. Missing clocks yield
  `missing_provenance`. The parser never fills one clock from another.
* Top-level `max_bytes` defaults to 524288 and can only be lowered.
  Top-level `budget_ms` defaults to 1000 and accepts integers from 1 through
  5000. A cooperative monotonic deadline covers parsing and projection.
  The reader checks between chunks, tags and data events. A timeout releases
  no partial rows. Use external isolation for a hard process-level limit.

## Read the report

The supplied `flat-register` reader handles one UTF-8 HTML table, a header
row of `th` cells and complete `td` rows with explicit end tags. It accepts
up to 64 columns, 1024 data rows, 8192 cells including headers and 512
anchors. Header labels may contain up to 256 characters. Nested or spanned
tables and conflicting fields fail closed.

| Output | Meaning |
| --- | --- |
| `status` | `parsed` means rows were recovered. An explicit paragraph saying “No results” or “No tenders found” alone permits `empty` on listings. An unfamiliar or broken page is `unparseable`. Login markers and MIME mismatches yield `unexpected_content`. |
| `source` | Reviewed tenant and selector, citation, URL, clocks, digest and release identifiers. A request rejected before binding has no source. |
| `observations` | One appearance per row. Its reference hashes the tenant key, URL, body digest, observed time, operation, table and one-based row. It identifies an observation, never a procurement. |
| `fields` | Ordered decoded labels and raw cell text, including whitespace, blank values and repeated unfamiliar labels. Each cell carries table, row and column. Unknown names stay null with a warning. |
| `documents` | File anchors include their original labels, one-based anchor numbers, source cells and URLs. An SBD token identifies a standard bidding document. An unfamiliar role stays null. |
| `next_page` | A separate listing intent comes from a unique `a rel="next"` with an optional positive `data-page` index. No link is followed. |

The row needs a Tender ID, Reference or Bid Number and a Title, Subject or
Work Description. A nonblank Corrigendum yields an amendment. Use
`amendments_for(report, source_key, official_id, lot)` for an exact lot match.
Blank or absent City, Lot, Corrigendum, Amount, Bid Value and EMD stay null.
This register uses Indian rupees. A nonnegative ungrouped amount with up to
15 integer and two fractional digits, optionally prefixed by ₹ or INR,
becomes an INR amount in integer paise. Unsupported wording stays unresolved.

File and Documents links resolve against the capture URL or the document's
explicit base. Only canonical static HTTPS paths on the same origin survive
as links. Unsupported file destinations yield a digest and warning. Treat
all text and link suggestions as untrusted. The reader recognizes common
login markers and explicit empty messages. Hidden and inert sections cannot
confirm an empty listing. The reader checks HTML hiding attributes, common
hidden classes and simple inline styles. It cannot evaluate external CSS or
script-driven layouts, or authenticate a page.

Use the [field history](../provenance/README.md) with the matching source
metadata, response bytes, sequence and named cells. Keep `raw` and `cell`,
give each selected field an explicit kind and retain the complete adapter
report for review. See the round-trip test in `tests/test_adapter.py`.

## Extend the reader

Use `adapter.replay(panel, reader=your_reader)` from Python. A trusted
`Reader` declares a name, release number, MIME type, operations and pagination
support. Its `parse(body, *, context, checkpoint)` method receives bytes,
immutable request and tenant information, and a deadline check to call
throughout processing. Return a `Page` with ordered `Row`, `Cell` and `Link`
objects. Raise `Unreadable` on ambiguous structure and `UnexpectedContent` for
a different content class. The shared layer handles scope, evidence, money,
warnings, references and navigation. See the pipe-delimited reader in the
tests for a second layout. Only reviewed offline readers should run here.
NIC, GeM, state and sector layouts still need their own integration tests.

## Verify the examples

```sh
python3 -B -m unittest discover -s adapter/tests
./tenderctl adapter replay --case P021.23 --out private/determinism
./tenderctl adapter replay --case C021.19 --out private/empty
./tenderctl adapter replay --case all --out private/adapter-check
```

Each original P021.01 through P021.26 produces its own
`evidence/adapter-replay/P021.nn/adapter-contract.json` by default.
C021.19 covers both P021.19 and P021.20. Later C selectors shift by one.
Every proof reruns a fresh copy and requires a specific defect to be caught.
The deadline example advances a test clock by one millisecond per checkpoint.
The compatibility example decodes the observation with a v1 reader. The
release example selects expectations by body digest and parser version,
preserving the earlier reading of Bid Value as an unfamiliar column.
