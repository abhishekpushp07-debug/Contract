# Inspect a saved tender detail table

Use Python 3.11+ with an IANA time-zone database. The private report traces
each reading to its original label, text, cell and response digest. It reads
local data only. Verify source identity, access rights, retention terms and
the accuracy of the capture separately. A successful inspection grants no
permission to fetch or publish anything.

## Try a local panel

From the repository root, prepare a synthetic capture in an owner-controlled
directory. The [adapter panel](../adapter/README.md) includes a dated official
citation for the exact page, a tenant-bound key and separate UTC clocks.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from base64 import b64encode
import json
from pathlib import Path
from sources.onboarding import evaluate

tenant = dict(buyer="water", source_id="board", tenant="north", selector="locks")
url = "https://water.example/locks/detail/33"
citation = dict(kind="official", source="Water directory p. 5", observed_at="2026-02-01T07:00:00Z")
identity = dict(candidates=[dict(tenant, url=url, display_name="Lock works")],
                links=[dict(tenant, url=url, evidence=citation)])
key = evaluate(identity)["profiles"][0]["source_key"]
html = """<table>
<tr><th>Tender ID</th><td>0033</td></tr>
<tr><th>Title</th><td>Lock repairs — Lot 5</td></tr>
<tr><th>EMD</th><td>Refer to NIT</td></tr>
<tr><th>Tender Fee</th><td>Nil</td></tr>
<tr><th>Estimate</th><td>INR 1.25 crore</td></tr>
<tr><th>Submission End</th><td>12 March 2026 15:00 IST</td></tr>
</table>"""
capture = dict(source_key=key, url=url, mime="text/html", body_b64=b64encode(html.encode()).decode(),
               observed_at="2026-03-02T06:00:00Z", fetched_at="2026-03-02T06:00:02Z",
               processed_at="2026-03-02T06:00:04Z")
panel = dict(identity=identity, request=dict(tenant, operation="detail", official_id="0033"),
             capture=capture)
with Path("private/detail.json").open("x", encoding="utf-8") as output:
    json.dump(panel, output)
PY
./tenderctl detail inspect --input private/detail.json --out private/detail-run
```

Read `private/detail-run/tender-detail.json`. Check `status` first. A zero
exit means a report was written, including for rejected or unreadable pages.
A parsed example has EMD state `reference`, tender fee 0, an INR estimate of
12500000 and a minute-precision cutoff at 09:30 UTC. The Python API
`from detail import inspect` accepts the same panel via `inspect(panel)`.
Invalid scope, duplicate roles or an unusable supplied notice can raise
`ValueError` and prevent output.

Use regular UTF-8 JSON files up to 2 MiB with unique members, padded standard
base64 and up to 512 KiB decoded per page or notice. An optional lowercase
`capture.sha256` pins each digest. Adapter byte and cooperative time limits
apply separately to each reader. Use local paths on a filesystem with hard
links. Each report requires a fresh name. Exclude credentials, personal
data and signed links. Keep both input and output private, as raw fields and
source details may be sensitive. Treat all original text as untrusted.

## Supported evidence

Supply one static UTF-8 HTML table with up to 128 rows. The grammar requires
explicit end tags, one text-only `th` and one text-only `td` per row. Optional
wrappers are `html`, `body` and `tbody`. Use complete HTML entities and no
attributes. Labels allow 256 characters and values 8192 before decoding.
Hidden content, scripts, forms and unfamiliar structures fail closed. The
reader recognizes common access prompts but cannot authenticate a capture.

* Give an exact Tender ID and a nonblank Title or Tender Title. Reference is
  separate. Organization Chain accepts two levels separated by `>`. Separate
  Issuing Organization and Issuing Office rows are also supported. See
  [the label and code tables](values.py) for every recognized spelling.
  Unknown labels remain in `unmapped` with their original row positions.
  Unknown category or status wording cannot supply a code.
* Estimate, accepted price, tender fee, processing fee and EMD have independent
  roles. For each, `amount` is an exact JSON integer for whole units and zero,
  or a decimal string for a nonzero unscaled price with a decimal point.
  Preserve the string and use arbitrary precision for large amounts. Inputs
  allow nonnegative numbers with up to 15 integer and two fractional digits,
  Indian or western comma grouping and an optional lakh or crore multiplier.
  Only an explicit ₹, INR, USD, EUR or GBP prefix identifies that amount's
  currency. Offered Currency remains its own fact.
* A missing EMD has no field. A present blank has state `blank` and null
  amount. Nil or a written zero has state `zero` and numeric 0. A referral such
  as “Refer to NIT” has state `reference`, literal referral and null amount.
  Unrecognized wording stays `unknown`. Exemption text alone establishes
  neither eligibility nor a zero deposit.
* Dates use [issuer time parsing](../provenance/README.md) without a default
  zone. The report retains precision and the reason an instant is missing.
  Issue, submission, pre-bid and opening events remain distinct. An end
  before the start or an opening before the end places the affected fields
  in `held_for_review` and withholds `cutoff`. Compare clocks only at shared
  precision. Calendar months remain months.

## Check a Notice Inviting Tender (NIT)

Optionally add `nit` to the top-level panel. Supply another complete adapter
panel for a reviewed, distinct text URL with the same tenant, selector and
exact tender ID. Set its MIME to `text/plain`. Use a UTF-8 text notice of up
to 128 pages separated by form feeds. Each page has exactly two heading lines
as shown below. Exactly one page also contains the third line.

```text
Notice Inviting Tender
Tender ID: 0033
Submission End: 12 March 2026 17:00 IST
```

A complete, zoned time can refine a matching date-only web row. The cutoff
cites the text notice digest, page and line while the web row keeps its day
precision. When both clocks have zones, compare them in UTC at their shared
precision. If a minute and an exact second agree, the cutoff cites whichever
source gave the second. A contradictory or incomplete notice blocks the
cutoff. The reader handles this narrow notice layout only. It performs no PDF extraction,
OCR, amendment resolution or live-page verification.

## Check the examples

```sh
python3 -B -m unittest discover -s detail/tests
./tenderctl detail inspect --case C029.08 --out private/amounts
./tenderctl detail inspect --case P029.26 --out private/notice
./tenderctl detail inspect --case all --out private/detail-examples
```

The original P029.01 through P029.26 cases each produce a separate
`P029.nn/tender-detail.json` under the requested directory. C029.08 runs
P029.08 and P029.09. Later C selectors shift by one. Each case includes a
synthetic panel, expected facts, decision, deterministic replay and a
targeted negative control. Cases 09–11 also show the blank, nil and referral
deposit states.
