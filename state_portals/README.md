# Inspect saved state procurement pages

Run `./tenderctl state inspect` from the repository root with Python 3.11+.
It reads local, approved HTML and writes a private JSON report. No requests,
retrieval, portal login, publication or withdrawal decisions occur. Check
source identity, permission to process and retention separately. Keep credentials,
signed links, personal information and restricted content out of input. Reports
include original field text and links. Treat those as untrusted.

## Try one issuer page

This example creates synthetic HTML with the Tripura column layout. The URL
identifies the layout. Nothing is downloaded.

```sh
umask 077
mkdir -p private
python3 -B - <<'PY'
from base64 import b64encode
from hashlib import sha256
import json
from pathlib import Path
from sources.onboarding import evaluate

layout = "tripura"
scope = dict(buyer="sample", source_id=layout, tenant=layout, selector="tenders")
endpoint = dict(scope, url="https://tripura.gov.in/tenders")
when = "2026-07-02T12:00:00Z"
proof = dict(kind="official", source="Synthetic directory", observed_at=when)
identity = dict(candidates=[dict(endpoint, display_name="Synthetic register")],
                links=[dict(endpoint, evidence=proof)])
profile, = evaluate(identity)["profiles"]
body = b"""<table>
<tr><th>Sr. No.</th><th>Title</th><th>Document</th><th>End Date</th></tr>
<tr><td>5</td><td>Tender regarding park maintenance</td>
<td><a href="/sites/default/files/park.pdf">Open</a></td>
<td>13-08-2026</td></tr></table>"""
capture = dict(source_key=profile["source_key"], url=profile["url"], mime="text/html",
               observed_at=when, fetched_at=when, processed_at=when,
               body_b64=b64encode(body).decode(), sha256=sha256(body).hexdigest())
panel = dict(layout=layout, identity=identity, request=dict(scope, operation="listing"),
             capture=capture)
with Path("private/sample-state.json").open("x", encoding="utf-8") as out:
    json.dump(panel, out)
PY
./tenderctl state inspect --input private/sample-state.json --out private/state-run
```

Read `private/state-run/state-tenant-observation.json`. Expect one invitation,
a listing end of 2026-08-13, an issuer-linked PDF and null values for
`official_id` and `deadline`. A zero exit means the report was written.
Check `status` and `warnings` before using rows. A malformed panel, changed
source, digest mismatch or occupied output name fails the command. Use a fresh
private directory on a filesystem supporting hard links. Concurrent writers
cannot replace a completed decision.

For an approved page, supply its original bytes, actual clocks and independent
directory citation using the [adapter capture contract](../adapter/README.md).
Set `layout`, `request.source_id` and `request.tenant` to the same lowercase
state name and `request.selector` to `tenders`. The buyer must match the cited
[onboarding identity](../sources/onboarding.md). In Python, call
`from state_portals import inspect` and then `inspect(panel)`.

| Layout and exact page | Expected labels in order | Interpretation |
| --- | --- | --- |
| `meghalaya`, `https://meghalaya.gov.in/tenders` | Sl. No, Title, Department, Date Released, Last Date | A title anchor may identify a numeric content page. Dates use English abbreviated months. A next-page query can supply a numeric hint. |
| `tripura`, `https://tripura.gov.in/tenders` | Sr. No., Title, Document, End Date | Each row keeps the listing URL. Document anchors may identify PDFs in the issuer's public files directory. Dates use DD-MM-YYYY. Pagination is unverified. |

These pages use the shared adapter's source binding, byte checks, reader
model and HTML table parser with a separate projection. The common projection
requires a printed tender ID. Here neither the serial, content path, title
nor row reference can establish one. The reference hashes the source key,
URL, response digest, observation clock and one-based data row. A listing
end alone cannot establish the submission deadline. PDF links remain
unverified and unfetched. Only same-origin numeric Meghalaya detail paths
and Tripura PDF paths with a single filename survive. The latter permit
encoded spaces and parentheses. Unsupported destinations yield a digest
and warning.

The title rules separate apparent invitations from `other_publications`.
Corrigenda and pre-bid replies need parent confirmation. Sales and unrelated
notifications fall outside procurement scope. The heading and asset-transfer
wording matter. An invitation to collect waste or build an examination results
portal can contain disposal or results in its subject. Unrecognized titles stay
unclassified. Review borderline cases manually. The observations describe
one supplied page. No archive, outcome, continuing status, full document
set or remaining page coverage follows from them.

## Inspect an ID-bearing register

Use `layout="state-register"` for separately reviewed, flat HTML registers
that print tender IDs. This path calls `adapter.replay` with a state reader.
It supports one to sixteen portals with up to 32 saved samples each. Generate
a synthetic panel and inspect its package-specific deadline change as follows.

```sh
python3 -B - <<'PY'
import json
from pathlib import Path
from state_portals.fixtures import bundle, portal, sample

site = portal("ridge", first_page=0, default_status="active", city_role="office")
sample(site, ["Lot", "Deadline", "City"],
       [("008", "Drain repairs", "A", "03-09-2026", "Harbour"),
        ("008", "Drain repairs", "B", "03-09-2026", "Harbour")],
       page=0, last_page=0, filter="Works")
sample(site, ["Lot", "Corrigendum", "Deadline"],
       [("008", "Drain repairs", "B", "EXT-1", "10-09-2026")],
       section="corrigenda", at="2026-06-08T10:00:00Z")
with Path("private/sample-register.json").open("x", encoding="utf-8") as out:
    json.dump(bundle(site), out)
PY
./tenderctl state inspect --input private/sample-register.json --out private/register-run
```

The `profiles` array should contain two lots under one tenant. Only B gets
the new deadline. In Python, `find_invitation(report, source_key, "008", "B")`
returns that exact sibling. Missing matches yield null. Original cells,
capture digests and section references stay attached. Array positions in
`observations[].sample` are zero-based. Cell coordinates include the header.

For real inputs replace the synthetic panel with reviewed evidence.

* Supply `portals` entries with `identity` (one verified profile),
  `environment` (`production` required for admission), `rules` and `pages`.
  Common test, sandbox and training URL tokens are excluded. The operator
  verifies environment and source classification independently.
* Each `rules.evidence` is a dated official citation like the example's
  directory proof. Optional rules are `default_status` (active or all),
  `first_page` (0 or 1), `city_role` (office or worksite), `district_role`
  (buyer or worksite), `bilingual` (hi-en), `archive_route` (public or
  unavailable), `mirror_url`, `refresh_minutes` and `outcomes` (unavailable).
  Unverified roles never establish a worksite. A cadence describes the
  source and grants no permission to poll. A closed sample and a cited public
  archive are both needed to mark an archive sampled.
* Every page has `request`, `capture` and a `section` of listing, closed,
  history, corrigenda or detail. The first four use a listing request. A
  detail request requires an exact `official_id`. The page may carry its own
  `identity` for a separately cited URL on the same origin, selector and
  source. Only detail pages can specify `authorized_documents`, a list of
  exact static same-origin URLs allowed as metadata. A drawing marked login
  required, CAPTCHA or bidder only creates a manual boundary.
* Group pages by section and optional `filter`. A printed Page and Last Page
  pair takes precedence over supplied `page` and `last_page` indices.
  Disagreement, duplicates or gaps in a declared range fail the panel.
  Without indices there is no range claim. Identical appearances merge only
  within one source, printed ID and lot. Conflicting values fail the panel.
* Use headers Tender ID and Title. With cited hi-en mapping, निविदा संख्या
  and शीर्षक also work. Optional Authority, Division, Lot and NIT remain
  separate. Other supported labels include City, District, Drawings,
  Documents, Status, Deadline, Corrigendum and numbered Town 1, Quantity 1
  pairs. Tender Fee and Processing Fee use ungrouped INR amounts with at most
  two decimals. Estimate (lakh) retains its source unit and converts to paise.
  Each estimate points to the sample, row reference and original labelled cell.
  EMD and EMD Exemption preserve the deposit and its qualification separately.
* A closed sample needs printed Status `closed`. Earlier history matches by
  exact identity and earlier observation time. A corrigendum needs its printed
  code. One matching explicit lot and valid DD-MM-YYYY Deadline can amend a
  non-closed sample with active or unspecified status. Conflicting amendments
  require manual review. Unsupported fields and unmatched changes raise warnings.

## Limits and checks

Use a regular UTF-8 JSON file up to 2 MiB without duplicate fields. For
each saved page, use padded base64 and MIME `text/html`. An optional lowercase
SHA-256 pin binds original bytes. The per-page `max_bytes` default and cap
are 524288. The cooperative `budget_ms` default is 1000 and cap is 5000.
Use process isolation for a hard deadline. The adapter accepts one
flat UTF-8 table with explicit end tags, up to 64 columns, 1024 data rows,
8192 cells and 512 anchors. It does not run scripts or evaluate external CSS.
Access walls, layout changes and malformed HTML cannot prove an empty archive.
A failed issuer parse releases no partial rows. An invalid register sample
fails the complete register panel.

```sh
python3 -B -m unittest discover -s state_portals/tests
./tenderctl state inspect --case C024.01 --out private/paired
./tenderctl state inspect --case P024.25 --out private/sibling
./tenderctl state inspect --case all --out private/examples
```

The original P024.01 through P024.26 examples each write one
`P024.nn/state-tenant-observation.json`. C024.01 selects both first examples.
C024.02 through C024.25 select the following P number. The proofs compare
independent expected facts, repeat a fresh input and exercise an intentional
error on the relevant field or lookup. In expected paths, `#` means list length.
